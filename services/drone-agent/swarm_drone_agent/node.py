"""Independent ROS wrapper for one ROS-free swarm_core participant."""

from __future__ import annotations

import argparse
import time

import rclpy
from rclpy.node import Node
from swarm_core.agent import Agent
from swarm_core.models import Bid, Claim, DroneState, Order
from swarm_msgs.msg import Envelope


def from_ros(msg: Envelope):
    if msg.kind == Envelope.ORDER:
        value = msg.order
        return Order(
            value.order_id, tuple(value.pickup), tuple(value.drop), value.priority,
            value.created_at, value.bidding_window,
        )
    if msg.kind == Envelope.BID:
        value = msg.bid
        return Bid(value.order_id, value.drone_id, value.cost, value.timestamp)
    if msg.kind == Envelope.CLAIM:
        value = msg.claim
        return Claim(value.order_id, value.owner, value.version, value.picked_up)
    return None


def to_ros(value, sender_id: int) -> Envelope:
    envelope = Envelope()
    envelope.sender_id = sender_id
    envelope.target_id = 0
    if isinstance(value, Bid):
        envelope.kind = Envelope.BID
        envelope.bid.order_id = value.order_id
        envelope.bid.drone_id = value.drone_id
        envelope.bid.cost = value.cost
        envelope.bid.timestamp = value.timestamp
    elif isinstance(value, Claim):
        envelope.kind = Envelope.CLAIM
        envelope.claim.order_id = value.order_id
        envelope.claim.owner = value.owner
        envelope.claim.version = value.version
        envelope.claim.picked_up = value.picked_up
    else:
        raise TypeError(f"unsupported core message: {type(value).__name__}")
    return envelope


class DroneAgent(Node):
    def __init__(self, drone_id: int) -> None:
        super().__init__(f"drone_agent_{drone_id}")
        self.drone_id = drone_id
        self.core = Agent(drone_id)
        self.inbox = []
        self.logged_claim_owners: dict[str, int] = {}
        self.position = (float(drone_id * 3), 0.0, 0.0)
        self.current_job = None
        self.tx = self.create_publisher(Envelope, f"/swarm/drone{drone_id}/tx", 10)
        self.rx = self.create_subscription(
            Envelope, f"/swarm/drone{drone_id}/rx", self.on_message, 10
        )
        self.last_heartbeat = 0.0
        self.timer = self.create_timer(0.1, self.tick)
        self.get_logger().info(
            f"Agent {drone_id} ready; sole receive subscription is /swarm/drone{drone_id}/rx"
        )

    def on_message(self, msg: Envelope) -> None:
        value = from_ros(msg)
        if value is not None:
            self.inbox.append(value)
            if isinstance(value, Order):
                self.get_logger().info(f"Received {value.order_id}")

    def publish_heartbeat(self, now: float) -> None:
        envelope = Envelope()
        envelope.kind = Envelope.HEARTBEAT
        envelope.sender_id = self.drone_id
        envelope.target_id = 0
        hb = envelope.heartbeat
        hb.drone_id = self.drone_id
        hb.x, hb.y, hb.z = self.position
        hb.battery = 100.0
        hb.current_job = self.current_job or ""
        self.tx.publish(envelope)
        self.last_heartbeat = now

    def tick(self) -> None:
        now = time.monotonic()
        if now - self.last_heartbeat >= 0.5:
            self.publish_heartbeat(now)
        state = DroneState(self.drone_id, self.position, 100.0, self.current_job)
        outgoing, goal = self.core.step(now, self.inbox, state)
        self.inbox.clear()
        for order_id, claim in sorted(self.core.accepted_claims.items()):
            if self.logged_claim_owners.get(order_id) != claim.owner:
                self.get_logger().info(
                    f"Claimed {order_id} for drone {claim.owner}"
                )
                self.logged_claim_owners[order_id] = claim.owner
        if goal is not None and self.current_job is None:
            self.current_job = next(
                (order_id for order_id, claim in self.core.accepted_claims.items()
                 if claim.owner == self.drone_id),
                None,
            )
            if self.current_job is not None:
                self.get_logger().info(f"Assigned {self.current_job}; goal={goal}")
        for value in outgoing:
            self.tx.publish(to_ros(value, self.drone_id))
            if isinstance(value, Bid):
                self.get_logger().info(
                    f"Bid {value.order_id}: cost={value.cost:.2f}"
                )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--drone-id", type=int, required=True)
    args = parser.parse_args()
    if not 1 <= args.drone_id <= 5:
        parser.error("--drone-id must be in 1..5")
    rclpy.init()
    node = DroneAgent(args.drone_id)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
