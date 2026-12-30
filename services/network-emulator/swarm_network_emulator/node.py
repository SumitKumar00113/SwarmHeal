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
        self.get_logger().info(
            f"Routing for {self.drone_count} drones: range={self.range_m:g} m, "
            f"max delay={self.max_delay:g} s, loss={self.loss_rate:g}"
        )

    def route_order(self, msg: Envelope) -> None:
        self.route(msg, 0)

    def route(self, msg: Envelope, source: int) -> None:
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
