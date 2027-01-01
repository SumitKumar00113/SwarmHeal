"""Independent ROS wrapper for one ROS-free swarm_core participant."""

from __future__ import annotations

import argparse
import time

import rclpy
from rclpy.node import Node
from swarm_core.agent import Agent
from swarm_core.models import Bid, Claim, DroneState, Heartbeat, Order
from swarm_core.predictor import load_energy_predictor
from swarm_msgs.msg import Envelope


def from_ros(msg: Envelope):
    if msg.kind == Envelope.ORDER:
        value = msg.order
        return Order(
            value.order_id, tuple(value.pickup), tuple(value.drop), value.priority,
            value.created_at, value.bidding_window,
            getattr(value, "payload_kg", 0.0),
        )
    if msg.kind == Envelope.BID:
        value = msg.bid
        return Bid(value.order_id, value.drone_id, value.cost, value.timestamp)
    if msg.kind == Envelope.CLAIM:
        value = msg.claim
        return Claim(value.order_id, value.owner, value.version, value.picked_up,
                     value.cost if value.cost >= 0.0 else None,
                     value.sender_id if value.sender_id > 0 else None, value.lost)
    if msg.kind == Envelope.HEARTBEAT:
        value = msg.heartbeat
        return Heartbeat(value.drone_id, value.timestamp, (value.x, value.y, value.z))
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
        envelope.claim.lost = value.lost
        envelope.claim.cost = -1.0 if value.cost is None else value.cost
        envelope.claim.sender_id = sender_id
    elif isinstance(value, Heartbeat):
        envelope.kind = Envelope.HEARTBEAT
        envelope.heartbeat.drone_id = value.drone_id
        envelope.heartbeat.timestamp = value.timestamp
        envelope.heartbeat.x, envelope.heartbeat.y, envelope.heartbeat.z = value.position
        envelope.heartbeat.battery = 100.0
        envelope.heartbeat.current_job = ""
    else:
        raise TypeError(f"unsupported core message: {type(value).__name__}")
    return envelope


class DroneAgent(Node):
    def __init__(self, drone_id: int) -> None:
        super().__init__(f"drone_agent_{drone_id}")
        self.drone_id = drone_id
        self.declare_parameter("energy_model_path", "")
        model_path = self.get_parameter("energy_model_path").value or None
        predictor, fallback_reason = load_energy_predictor(model_path)
        zone_centers = {agent_id: (agent_id * 3.0, 0.0, 0.0) for agent_id in range(1, 6)}
        self.core = Agent(drone_id, fleet_ids=range(1, 6), home_zones=zone_centers,
                          waiting_limit=20.0, depot=(0.0, 0.0, 0.0),
                          energy_predictor=predictor)
        if fallback_reason is None:
            self.get_logger().info("Loaded trained route-energy predictor")
        else:
            self.get_logger().warning(
                f"Using distance-only route-energy fallback: {fallback_reason}"
            )
        self.inbox = []
        self.logged_claim_owners: dict[str, int] = {}
        self.logged_failures: set[int] = set()
        self.logged_reassignments: set[str] = set()
        self.position = (float(drone_id * 3), 0.0, 0.0)
        self.current_job = None
        self.tx = self.create_publisher(Envelope, f"/swarm/drone{drone_id}/tx", 10)
        self.rx = self.create_subscription(
            Envelope, f"/swarm/drone{drone_id}/rx", self.on_message, 10
        )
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

    def tick(self) -> None:
        now = time.monotonic()
        state = DroneState(self.drone_id, self.position, 100.0, self.current_job)
        outgoing, goal = self.core.step(now, self.inbox, state)
        self.inbox.clear()
        for failed_id, detected_at in self.core.failure_detections.items():
            if failed_id not in self.logged_failures:
                self.logged_failures.add(failed_id)
                self.get_logger().warning(f"Detected failure of drone {failed_id} at {detected_at:.2f}")
        for order_id in self.core.reassigned_order_ids - self.logged_reassignments:
            self.logged_reassignments.add(order_id)
            self.get_logger().warning(f"Reassigned unpicked order {order_id}")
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
