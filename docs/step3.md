# Step 3: message and agent baseline

This ROS 2 Jazzy ros-base run uses static 2D agent positions and does not start PX4 or Gazebo. `swarm_msgs` defines `Heartbeat`, `Order`, `Bid`, and `Claim`; `Envelope` carries one of those typed messages. Each agent subscribes to exactly its own `/swarm/droneN/rx` topic and sends through its `/swarm/droneN/tx` topic. Orders enter through `/swarm/orders/tx`, then the emulator applies the scenario's range, delay, and loss settings.

The scenario is JSON, which is also valid YAML, so Python's standard library can load it without adding a YAML dependency.

## Copy and build on Ubuntu 24.04

```bash
source /opt/ros/jazzy/setup.bash
source "$HOME/ros2_px4_ws/install/setup.bash"
sudo apt update
sudo apt install -y python3-colcon-common-extensions

mkdir -p "$HOME/swarmheal_step3_ws/src"
cp -a "/mnt/c/Users/Sumit Mahaseth/OneDrive/Desktop/PROGRAMMING/Swarm Heal/libs/swarm_msgs" "$HOME/swarmheal_step3_ws/src/"
cp -a "/mnt/c/Users/Sumit Mahaseth/OneDrive/Desktop/PROGRAMMING/Swarm Heal/libs/swarm_core" "$HOME/swarmheal_step3_ws/src/"
cp -a "/mnt/c/Users/Sumit Mahaseth/OneDrive/Desktop/PROGRAMMING/Swarm Heal/services/network-emulator" "$HOME/swarmheal_step3_ws/src/"
cp -a "/mnt/c/Users/Sumit Mahaseth/OneDrive/Desktop/PROGRAMMING/Swarm Heal/services/order-service" "$HOME/swarmheal_step3_ws/src/"
cp -a "/mnt/c/Users/Sumit Mahaseth/OneDrive/Desktop/PROGRAMMING/Swarm Heal/services/drone-agent" "$HOME/swarmheal_step3_ws/src/"

cd "$HOME/swarmheal_step3_ws"
colcon build --symlink-install --base-paths src
source "$HOME/swarmheal_step3_ws/install/setup.bash"
```

## Run the five-agent baseline

Run this in one Ubuntu terminal. It starts the emulator, five independent agent processes, and then the order service. Logs and process IDs are saved under `~/swarmheal_step3_run`.

```bash
source /opt/ros/jazzy/setup.bash
source "$HOME/swarmheal_step3_ws/install/setup.bash"
RUN_DIR="$HOME/swarmheal_step3_run"
SCENARIO="/mnt/c/Users/Sumit Mahaseth/OneDrive/Desktop/PROGRAMMING/Swarm Heal/scenarios/step3.json"
mkdir -p "$RUN_DIR"

setsid ros2 run swarm_network_emulator network_emulator --scenario "$SCENARIO" >"$RUN_DIR/network.log" 2>&1 &
echo $! >"$RUN_DIR/network.pid"
sleep 1
for id in 1 2 3 4 5; do
  setsid ros2 run swarm_drone_agent drone_agent --drone-id "$id" >"$RUN_DIR/drone-$id.log" 2>&1 &
  echo $! >"$RUN_DIR/drone-$id.pid"
done
sleep 2
setsid ros2 run swarm_order_service order_service --scenario "$SCENARIO" >"$RUN_DIR/orders.log" 2>&1 &
echo $! >"$RUN_DIR/orders.pid"
```

## Check that the other agents continue after one stops

Allow the first two seeded orders to pass, stop drone 3, then verify that all four remaining agents receive a later order:

```bash
RUN_DIR="$HOME/swarmheal_step3_run"
sleep 12
kill -INT -- "-$(cat "$RUN_DIR/drone-3.pid")"
sleep 12
grep -H "Received order-003" "$RUN_DIR"/drone-{1,2,4,5}.log
grep -H "Bid order-003" "$RUN_DIR"/drone-{1,2,4,5}.log
```

Both greps should show the later order for each of the four running agents, and the bid lines prove each one continued through the core decision loop. The source log should also show that it published that order:

```bash
grep "Published order-003" "$RUN_DIR/orders.log"
```

Stop the remaining processes when done:

```bash
RUN_DIR="$HOME/swarmheal_step3_run"
for id in 1 2 4 5; do kill -INT -- "-$(cat "$RUN_DIR/drone-$id.pid")" 2>/dev/null || true; done
kill -INT -- "-$(cat "$RUN_DIR/orders.pid")" 2>/dev/null || true
kill -INT -- "-$(cat "$RUN_DIR/network.pid")" 2>/dev/null || true
```

This verifies that a stopped agent does not stop routing, order generation, or delivery to other agents. It does not add failure detection or reassign the stopped agent's claimed work.
