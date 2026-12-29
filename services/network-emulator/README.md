# Network emulator

ROS 2 node that routes each drone's `tx` topic to its `rx` topic while applying configured range, delay, loss, and network splits. It transports messages and does not choose order owners.
