# Architecture

## Process boundaries

Each service runs in its own process and container. Services exchange runtime data only through ROS 2 topics; one service must not import another service's code. Shared behavior belongs in `libs/`.

`swarm_core` is plain Python and never imports ROS. A drone agent wraps this library and owns its bidding, battery prediction, and recovery decisions. Each agent reads only its own state and messages it has received.

All drone-to-drone messages pass through the network emulator. Drone N publishes to `/swarm/droneN/tx` and subscribes only to `/swarm/droneN/rx`. The order source also publishes through the emulator. The emulator applies range, delay, loss, and split behavior; it does not decide task ownership. `/sim/fault` carries fault requests: the emulator handles link faults, the hub handles hub loss, and each drone agent handles its own failure.

The dashboard displays state and injects faults. It makes no delivery decisions. A scenario file supplies the random seed and run inputs.

## Shared message intent

- `Heartbeat`: drone ID, position, battery, current job
- `Order`: order ID, pickup, drop, priority
- `Bid`: order ID, drone ID, cost, timestamp
- `Claim`: order ID, owner, version, picked-up flag

## Split and merge behavior

Orders have home zones. A split group handles orders in zones it covers; orders waiting beyond a configured limit can be taken by another group to avoid stranding parcels. On reconnect, a picked-up parcel stays with its carrier. For other orders, the lowest-cost valid claim wins.

## Baselines and measurements

Compare SwarmHeal, a hub-based central planner, and a plain auction using the same seeded orders and faults. Record deliveries, delivery time, wasted trips, recovery time, distance flown, and messages sent. Use `tools/sim2d/` for many runs and the 3D simulator for a smaller confirming set.

## Build sequence

1. Create the structure, pin a PX4 release, and verify one x500 takeoff, waypoint, and landing.
2. Implement and test `swarm_core` models and bidding in `sim2d`.
3. Add messages, network emulation, and five independent agents (R1-R4).
4. Add failure detection, split/merge, and battery safety (R5-R7).
5. Train and integrate the per-agent battery predictor (R8).
6. Add the dashboard and repeatable test runner (R9-R11).
7. Compare all three designs with identical scenarios.

Do not begin a later milestone until the current milestone's checks pass.
