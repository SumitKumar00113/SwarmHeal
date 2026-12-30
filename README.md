# SwarmHeal

SwarmHeal is a decentralized multi-drone delivery simulation. Each drone runs an independent agent; the hub is used only by the central-planner baseline. Agent communication is routed through the network emulator.

## Project status

Step 1 passed on the user's Ubuntu setup (takeoff, waypoint, and landing), and step 2 is complete. Step 3 now has the typed swarm messages, scenario-driven network emulator, seeded order source, and independent ROS wrappers around `swarm_core`. Build and run it using [docs/step3.md](docs/step3.md); the ROS integration and agent-isolation check still need to be run on Ubuntu.

## Pinned stack

- Ubuntu 24.04, Python 3.12, ROS 2 Jazzy
- PX4 v1.18.0 with `px4_msgs` branch `release/1.18`
- Gazebo Harmonic and the PX4 x500 vehicle
- uXRCE-DDS, `rclpy`, `rosbridge_suite`
- React, Vite, TypeScript, `roslibjs`
- scikit-learn and pytest

Keep `third_party/px4_msgs` on the branch matching the PX4 firmware. Do not build against `main` unless the firmware is also built from PX4 `main`.

## Layout

- `services/`: separate ROS processes and container build definitions
- `libs/swarm_core/`: ROS-independent Python logic
- `libs/swarm_msgs/`: ROS message definitions
- `tools/sim2d/`: fast repeatable logic simulation
- `tools/ai-training/`: battery model data, training and evaluation
- `scenarios/`: seeded experiment inputs
- `deploy/`: Compose configuration and environment example
- `docs/`: architecture and milestone notes

See [docs/architecture.md](docs/architecture.md) and [docs/first-flight.md](docs/first-flight.md).
