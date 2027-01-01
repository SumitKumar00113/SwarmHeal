"""Scenario-configured ROS 2 topic router for the step 3 baseline."""

from __future__ import annotations

import argparse
import copy
import heapq
import json
import math
import random
import time

import rclpy
from rclpy.node import Node
from swarm_msgs.msg import Envelope
from swarm_msgs.srv import Fault


class NetworkEmulator(Node):
    def __init__(self, scenario: dict) -> None:
        super().__init__("swarm_network_emulator")
        network = scenario["network"]
        self.drone_count = int(scenario["fleet"]["drone_count"])
        self.range_m = float(network["range_m"])
        self.max_delay = float(network["max_message_delay_s"])
        self.loss_rate = float(network["loss_rate"])
        if self.range_m <= 0 or self.max_delay < 0 or not 0 <= self.loss_rate <= 1:
            raise ValueError("network range, delay, or loss_rate is invalid")
        self.rng = random.Random(int(scenario["seed"]))
        self.positions: dict[int, tuple[float, float, float]] = {}
        self.failed_drones: set[int] = set()
        self.split_groups: tuple[set[int], set[int]] | None = None
        self.pending: list[tuple[float, int, int, Envelope]] = []
        self.sequence = 0
        self.rx_publishers = {
            drone_id: self.create_publisher(Envelope, f"/swarm/drone{drone_id}/rx", 10)
            for drone_id in range(1, self.drone_count + 1)
        }
        self.tx_subscriptions = [
            self.create_subscription(
                Envelope,
                f"/swarm/drone{drone_id}/tx",
                lambda msg, source=drone_id: self.route(msg, source),
                10,
            )
            for drone_id in range(1, self.drone_count + 1)
        ]
        self.tx_subscriptions.append(
            self.create_subscription(Envelope, "/swarm/orders/tx", self.route_order, 10)
        )
        self.timer = self.create_timer(0.02, self.deliver_ready)
        self.fault_service = self.create_service(Fault, "/sim/fault", self.handle_fault)
        self.get_logger().info(
            f"Routing for {self.drone_count} drones: range={self.range_m:g} m, "
            f"max delay={self.max_delay:g} s, loss={self.loss_rate:g}"
        )

    def handle_fault(self, request, response):
        action = request.action.strip().lower()
        if action == "fail":
            if not 1 <= request.drone_id <= self.drone_count:
                response.message = "drone_id is outside the fleet"
            else:
                self.failed_drones.add(request.drone_id)
                self.pending = [entry for entry in self.pending if entry[2] != request.drone_id]
                heapq.heapify(self.pending)
                response.accepted = True
                response.message = f"drone {request.drone_id} traffic disabled"
        elif action == "recover":
            self.failed_drones.discard(request.drone_id)
            response.accepted = True
            response.message = f"drone {request.drone_id} traffic restored"
        elif action == "split":
            group_a, group_b = set(request.group_a), set(request.group_b)
            fleet = set(range(1, self.drone_count + 1))
            if not group_a or not group_b or group_a & group_b or group_a | group_b != fleet:
                response.message = "groups must be disjoint, nonempty, and cover the fleet"
            else:
                self.split_groups = (group_a, group_b)
                response.accepted = True
                response.message = "network split applied"
        elif action == "reconnect":
            self.split_groups = None
            response.accepted = True
            response.message = "network reconnected"
        else:
            response.message = "action must be fail, recover, split, or reconnect"
        if response.accepted:
            self.get_logger().warning(f"Fault action {action}: {response.message}")
        return response

    def route_order(self, msg: Envelope) -> None:
        self.route(msg, 0)

    def route(self, msg: Envelope, source: int) -> None:
        if source in self.failed_drones or msg.sender_id in self.failed_drones:
            return
        if msg.kind == Envelope.HEARTBEAT:
            p = msg.heartbeat
            self.positions[p.drone_id] = (p.x, p.y, p.z)
        source_pos = (0.0, 0.0, 0.0) if source == 0 else self.positions.get(source)
        if source_pos is None:
            return
        now = time.monotonic()
        for destination in range(1, self.drone_count + 1):
            if destination == source or (msg.target_id not in (0, destination)):
                continue
            if destination in self.failed_drones:
                continue
            if self.split_groups is not None:
                group_a, group_b = self.split_groups
                if (source in group_a and destination in group_b) or (source in group_b and destination in group_a):
                    continue
            destination_pos = self.positions.get(destination)
            if destination_pos is None or math.dist(source_pos, destination_pos) > self.range_m:
                continue
            if self.rng.random() < self.loss_rate:
                continue
            self.sequence += 1
            delay = self.rng.uniform(0.0, self.max_delay)
            heapq.heappush(
                self.pending,
                (now + delay, self.sequence, destination, copy.deepcopy(msg)),
            )

    def deliver_ready(self) -> None:
        now = time.monotonic()
        while self.pending and self.pending[0][0] <= now:
            _, _, destination, msg = heapq.heappop(self.pending)
            self.rx_publishers[destination].publish(msg)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", required=True)
    args = parser.parse_args()
    with open(args.scenario, encoding="utf-8") as stream:
        scenario = json.load(stream)
    rclpy.init()
    node = NetworkEmulator(scenario)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
