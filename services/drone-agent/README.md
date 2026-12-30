# Drone agent

One ROS 2 process per drone (`--drone-id 1..5`). This thin wrapper calls `swarm_core`, publishes to `/swarm/droneN/tx`, and subscribes only to its own `/swarm/droneN/rx`. Step 3 uses static 2D positions and does not connect to PX4.

Implementation starts after the single-drone first-flight exit check passes.
