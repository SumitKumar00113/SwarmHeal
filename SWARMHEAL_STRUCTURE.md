# SwarmHeal: microservice folder structure

Instructions for the coding agent. Read `docs/SwarmHeal_PRD.pdf` first, then follow this layout.

## Stack
Ubuntu 24.04, Python 3.12, ROS 2 Jazzy (rclpy), PX4 SITL (x500), Gazebo Harmonic, uXRCE-DDS with px4_msgs, React + Vite + TypeScript + roslibjs, rosbridge_suite, scikit-learn, pytest, Docker Compose.

## Folder structure

```text
swarmheal/
├── services/                      # one process and one container each
│   ├── drone-agent/               # run 5 times, DRONE_ID = 1..5
│   │   ├── src/swarm_agent/       # agent_node.py, px4_driver.py
│   │   ├── config/
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   └── README.md
│   ├── network-emulator/
│   │   ├── src/swarm_net/         # range, delay, loss, splits
│   │   ├── config/
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   └── README.md
│   ├── order-service/
│   │   ├── src/order_source/
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   └── README.md
│   ├── hub/
│   │   ├── src/hub_node/          # runs the central planner baseline
│   │   ├── tests/
│   │   ├── Dockerfile
│   │   └── README.md
│   ├── simulator/
│   │   ├── worlds/
│   │   ├── models/
│   │   ├── scripts/               # start PX4 instances
│   │   ├── Dockerfile
│   │   └── README.md
│   ├── dashboard-gateway/         # rosbridge, port 9090
│   │   ├── launch/
│   │   ├── Dockerfile
│   │   └── README.md
│   └── dashboard/
│       ├── src/{components,hooks,types}/
│       ├── tests/
│       ├── package.json
│       ├── Dockerfile
│       └── README.md
├── libs/
│   ├── swarm_core/                # plain Python, never imports ROS
│   │   ├── swarm_core/            # models, agent, bidding, membership, merge,
│   │   │                          # zones, energy, predictor, baselines
│   │   ├── tests/
│   │   └── pyproject.toml
│   └── swarm_msgs/msg/            # Heartbeat, Order, Bid, Claim
├── tools/
│   ├── sim2d/                     # fast repeatable runs
│   └── ai-training/               # dataset.py, train.py, evaluate.py, models/
├── third_party/px4_msgs/          # branch matching the PX4 version
├── scenarios/                     # YAML: orders, faults, seed
├── tests/integration/
├── deploy/                        # compose.yaml, .env.example
├── scripts/                       # setup
└── docs/
```

## Service rules
- Services talk only through ROS 2 topics. No service imports another service's code.
- Shared code lives in `libs/`. Docker builds use the repository root as context.
- `drone-agent` is a thin ROS wrapper around `swarm_core`. Bidding, recovery and battery prediction run inside each agent, never as central services.
- All drone messages go through `network-emulator`: agents publish on `/swarm/droneN/tx` and subscribe only to their own `/swarm/droneN/rx`.
- `order-service` sends orders through the emulator too, and keeps working when the hub is lost.
- `/sim/fault`: the emulator handles link faults and splits, `hub` handles hub loss, and `drone-agent` handles its own failure.
- The dashboard only displays data and injects faults. It makes no delivery decisions.
- Every run is set by a scenario file with a random seed.

## Working assumptions (change if needed)
- The hub is a coordinator that the central planner depends on. SwarmHeal drones work without it.
- A parcel carried by a failed drone is reported as lost.
- A wasted trip is a flight towards an order that another drone completes, or that is abandoned.

## Build order
Finish and test each step before starting the next.
1. Create the structure. Choose one PX4 version and fly one drone: take-off, waypoint, landing.
2. `swarm_core` models, bidding and tests, run in `sim2d`.
3. Messages, network emulator and five independent agents (R1–R4).
4. Failure detection, split merge and battery rules (R5–R7).
5. Train the AI predictor and add it to the agent (R8).
6. Dashboard and repeatable test runner (R9–R11).
7. Compare SwarmHeal, central planner and plain auction under the same scenarios.
