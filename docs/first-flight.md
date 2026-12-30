# First flight: PX4 x500 SITL

## Pins

- Ubuntu 24.04
- ROS 2 Jazzy
- PX4-Autopilot v1.18.0
- `px4_msgs` branch `release/1.18`
- Gazebo Harmonic, x500 model

PX4's current ROS 2 guide recommends Jazzy on Ubuntu 24.04. The message definitions must match the PX4 release. See the [PX4 ROS 2 guide](https://docs.px4.io/main/en/ros2/user_guide) and [`px4_msgs` compatibility table](https://github.com/PX4/px4_msgs#supported-versions-and-compatibility).

## First-flight exit check

Run this on the Ubuntu 24.04 host after setting up the PX4, ROS 2, and Gazebo prerequisites. The helper clones the pinned PX4 source (including submodules) on first use and starts one x500 SITL instance:

```bash
./services/simulator/scripts/start_x500_sitl.sh
```

Then:

1. Confirm Gazebo starts and PX4 reports a connected simulator.
2. Start the uXRCE-DDS client/agent path and confirm the `/px4_1` ROS namespace and expected topics with `ros2 topic list`.
3. Use a small ROS 2 offboard node to arm, take off, fly one safe waypoint, and land.
4. Record the exact commands and observed result here before starting swarm-core implementation.

Step 1 passed on the user's Ubuntu system: takeoff, waypoint, and landing completed. Step 2 is complete. The step 3 ROS integration and stopped-agent isolation check are documented in [step3.md](step3.md) and still need to be run on Ubuntu.
