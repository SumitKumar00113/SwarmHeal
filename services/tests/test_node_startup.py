"""Construct ROS nodes to catch startup-time attribute collisions."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


def _start_ros():
    rclpy = pytest.importorskip("rclpy")
    already_ok = rclpy.ok()
    if not already_ok:
        rclpy.init()
    return rclpy, not already_ok


def test_swarm_service_nodes_construct() -> None:
    rclpy, should_shutdown = _start_ros()
    from swarm_drone_agent.node import DroneAgent
    from swarm_network_emulator.node import NetworkEmulator
    from swarm_order_service.node import OrderService

    scenario = {
        "seed": 1729,
        "fleet": {"drone_count": 5},
        "network": {"range_m": 100.0, "max_message_delay_s": 0.1, "loss_rate": 0.0},
        "orders": {"count": 1, "interval_s": 1.0, "bidding_window_s": 1.0},
    }
    nodes = []
    try:
        nodes.append(NetworkEmulator(scenario))
        nodes.append(OrderService(scenario))
        nodes.append(DroneAgent(1))
    finally:
        for node in nodes:
            node.destroy_node()
        if should_shutdown and rclpy.ok():
            rclpy.shutdown()


def test_simulator_node_constructs() -> None:
    pytest.importorskip("px4_msgs")
    rclpy, should_shutdown = _start_ros()
    script = Path(__file__).parents[1] / "simulator" / "scripts" / "first_flight_waypoint.py"
    spec = importlib.util.spec_from_file_location("first_flight_waypoint", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    node = None
    try:
        node = module.FirstFlightWaypoint()
    finally:
        if node is not None:
            node.destroy_node()
        if should_shutdown and rclpy.ok():
            rclpy.shutdown()
