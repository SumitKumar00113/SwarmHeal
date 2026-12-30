# Network emulator

ROS 2 node that routes typed messages through the scenario-configured range, delay, and loss model. Agents publish on `/swarm/droneN/tx` and each subscribes only to `/swarm/droneN/rx`. The step 3 emulator does not implement partitions or failure detection.
