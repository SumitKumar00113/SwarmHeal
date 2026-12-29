# Drone agent

One ROS 2 process per drone (`DRONE_ID=1..5`). This thin wrapper will call `libs/swarm_core`; it owns the drone's decision loop and PX4 interface. It must publish only to `/swarm/droneN/tx` and subscribe only to `/swarm/droneN/rx` for swarm traffic.

Implementation starts after the single-drone first-flight exit check passes.
