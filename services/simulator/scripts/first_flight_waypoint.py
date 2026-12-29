#!/usr/bin/env python3
"""PX4 v1.18 single-vehicle takeoff, waypoint, and land check."""

import math
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, DurabilityPolicy

from px4_msgs.msg import (
    OffboardControlMode,
    TrajectorySetpoint,
    VehicleCommand,
    VehicleCommandAck,
    VehicleLocalPosition,
    VehicleStatus,
)


NS = "/px4_1"
# PX4 instance 0 uses MAV system ID 1 (instance index + 1).
TARGET_SYSTEM = 1
TAKEOFF_Z = -2.0  # PX4 local NED: negative z is up.
WAYPOINT = (3.0, 0.0, -2.0)
POSITION_TOLERANCE = 0.25


class FirstFlightWaypoint(Node):
    def __init__(self):
        super().__init__("first_flight_waypoint")
        qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
        )

        self.mode_pub = self.create_publisher(
            OffboardControlMode, f"{NS}/fmu/in/offboard_control_mode", qos
        )
        self.setpoint_pub = self.create_publisher(
            TrajectorySetpoint, f"{NS}/fmu/in/trajectory_setpoint", qos
        )
        self.command_pub = self.create_publisher(
            VehicleCommand, f"{NS}/fmu/in/vehicle_command", qos
        )
        self.create_subscription(
            VehicleLocalPosition,
            f"{NS}/fmu/out/vehicle_local_position_v1",
            self.on_position,
            qos,
        )
        self.create_subscription(
            VehicleStatus,
            f"{NS}/fmu/out/vehicle_status_v4",
            self.on_status,
            qos,
        )
        self.create_subscription(
            VehicleCommandAck,
            f"{NS}/fmu/out/vehicle_command_ack_v1",
            self.on_command_ack,
            qos,
        )

        self.position = None
        self.armed = False
        self.offboard = False
        self.landed = False
        self.phase = "prestream"
        self.started = time.monotonic()
        self.phase_started = self.started
        self.last_command = 0.0
        self.takeoff_xy = None
        self.timer = self.create_timer(0.1, self.tick)
        self.get_logger().info("Waiting for /px4_1 PX4 telemetry")

    def on_position(self, msg):
        self.position = msg

    def on_status(self, msg):
        self.armed = msg.arming_state == VehicleStatus.ARMING_STATE_ARMED
        self.offboard = msg.nav_state == VehicleStatus.NAVIGATION_STATE_OFFBOARD

    def on_command_ack(self, msg):
        if msg.result != VehicleCommandAck.VEHICLE_CMD_RESULT_ACCEPTED:
            self.get_logger().warning(
                f"PX4 command {msg.command} was not accepted (result {msg.result})"
            )

    def now_us(self):
        return self.get_clock().now().nanoseconds // 1000

    def send_command(self, command, p1=0.0, p2=0.0):
        msg = VehicleCommand()
        msg.timestamp = self.now_us()
        msg.param1 = float(p1)
        msg.param2 = float(p2)
        msg.command = command
        msg.target_system = TARGET_SYSTEM
        msg.target_component = 1
        msg.source_system = 1
        msg.source_component = 1
        msg.from_external = True
        msg.confirmation = 0
        self.command_pub.publish(msg)

    def publish_position_setpoint(self, x, y, z):
        mode = OffboardControlMode()
        mode.timestamp = self.now_us()
        mode.position = True
        mode.velocity = False
        mode.acceleration = False
        mode.attitude = False
        mode.body_rate = False
        self.mode_pub.publish(mode)

        sp = TrajectorySetpoint()
        sp.timestamp = self.now_us()
        sp.position = [float(x), float(y), float(z)]
        sp.yaw = float("nan")
        self.setpoint_pub.publish(sp)

    def close_to(self, target):
        p = self.position
        return math.sqrt(
            (p.x - target[0]) ** 2 + (p.y - target[1]) ** 2 + (p.z - target[2]) ** 2
        ) <= POSITION_TOLERANCE

    def fail(self, reason):
        self.get_logger().error(reason)
        rclpy.shutdown()

    def tick(self):
        now = time.monotonic()
        if now - self.started > 120.0:
            self.fail("Timed out; stopping the waypoint node")
            return
        if self.position is None:
            return

        if self.phase in ("prestream", "takeoff", "waypoint"):
            target = (
                (self.position.x, self.position.y, TAKEOFF_Z)
                if self.phase == "prestream"
                else ((self.takeoff_xy[0], self.takeoff_xy[1], TAKEOFF_Z)
                      if self.phase == "takeoff" else WAYPOINT)
            )
            self.publish_position_setpoint(*target)

            if self.phase == "prestream":
                if now - self.phase_started >= 1.5:
                    self.send_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
                    self.send_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1.0)
                    if self.position.xy_valid and self.position.z_valid:
                        self.takeoff_xy = (self.position.x, self.position.y)
                        self.phase = "takeoff"
                        self.phase_started = now
                        self.last_command = now
                        self.get_logger().info("Offboard requested; climbing to 2 m")
            elif self.phase == "takeoff":
                if (not self.armed or not self.offboard) and now - self.last_command >= 1.0:
                    self.send_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
                    self.send_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1.0)
                    self.last_command = now
                if self.armed and self.offboard and self.close_to(target):
                    self.phase = "waypoint"
                    self.phase_started = now
                    self.get_logger().info("At 2 m; flying to NED waypoint (3, 0, -2)")
            elif self.phase == "waypoint" and self.close_to(target):
                self.phase = "land"
                self.phase_started = now
                self.get_logger().info("Waypoint reached; requesting land")

        elif self.phase == "land":
            if now - self.last_command >= 1.0:
                self.send_command(VehicleCommand.VEHICLE_CMD_NAV_LAND)
                self.last_command = now
            # With no land-detected topic in the advertised interface, consider
            # landing complete once PX4 reports the vehicle disarmed after the
            # land command has been sent.
            if not self.armed and now - self.phase_started >= 2.0:
                self.get_logger().info("Landed. Step 1 waypoint check complete.")
                rclpy.shutdown()


def main():
    rclpy.init()
    node = FirstFlightWaypoint()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
