"""Reproducible order generator; orders enter the swarm through the emulator."""

from __future__ import annotations

import argparse
import json
import random
import time

import rclpy
from rclpy.node import Node
from swarm_msgs.msg import Envelope


class OrderService(Node):
    def __init__(self, scenario: dict) -> None:
        super().__init__("swarm_order_service")
        self.rng = random.Random(int(scenario["seed"]))
        settings = scenario["orders"]
        self.total = int(settings["count"])
        self.interval = float(settings["interval_s"])
        self.window = float(settings["bidding_window_s"])
        self.sent = 0
        self.publisher = self.create_publisher(Envelope, "/swarm/orders/tx", 10)
        self.timer = self.create_timer(self.interval, self.publish_next)
        self.get_logger().info(
            f"Seed {scenario['seed']}: publishing {self.total} orders through the emulator"
        )

    def publish_next(self) -> None:
        if self.sent >= self.total:
            self.timer.cancel()
            self.get_logger().info("All seeded orders published; order source remains available")
            return
        now = time.monotonic()
        msg = Envelope()
        msg.kind = Envelope.ORDER
        msg.sender_id = 0
        msg.target_id = 0
        msg.order.order_id = f"order-{self.sent + 1:03d}"
        msg.order.pickup = [self.rng.uniform(-20.0, 20.0), self.rng.uniform(-20.0, 20.0), 0.0]
        msg.order.drop = [self.rng.uniform(-20.0, 20.0), self.rng.uniform(-20.0, 20.0), 0.0]
        msg.order.priority = self.rng.randint(1, 3)
        msg.order.created_at = now
        msg.order.bidding_window = self.window
        self.publisher.publish(msg)
        self.sent += 1
        self.get_logger().info(f"Published {msg.order.order_id} ({self.sent}/{self.total})")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", required=True)
    args = parser.parse_args()
    with open(args.scenario, encoding="utf-8") as stream:
        scenario = json.load(stream)
    rclpy.init()
    node = OrderService(scenario)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
