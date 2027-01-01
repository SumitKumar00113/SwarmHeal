#!/usr/bin/env bash
ROOT="${1:-$HOME/swarmheal_step6_ws}"
VENV_SITE="$HOME/swarmheal_venv/lib/python3.12/site-packages"
MODEL_PATH="${SWARM_ENERGY_MODEL:-$ROOT/src/tools/ai-training/models/energy_hgbr.joblib}"
export PYTHONPATH="$VENV_SITE${PYTHONPATH:+:$PYTHONPATH}"
export SWARM_ENERGY_MODEL="$MODEL_PATH"
RUN_DIR="${TMPDIR:-/tmp}/swarmheal_step6_checks"
mkdir -p "$RUN_DIR"
SCENARIO="$RUN_DIR/scenario.json"
cat >"$SCENARIO" <<'JSON'
{"seed":1729,"fleet":{"drone_count":5},"network":{"range_m":100.0,"max_message_delay_s":0.05,"loss_rate":0.0},"orders":{"count":20,"interval_s":1.0,"bidding_window_s":0.5}}
JSON

source /opt/ros/jazzy/setup.bash || exit 1
cd "$ROOT" || exit 1
colcon build --base-paths "$ROOT/src" --parallel-workers 2
if [[ $? -ne 0 ]]; then
  echo "FAIL: colcon build"
  exit 1
fi
source "$ROOT/install/setup.bash" || exit 1

cleanup() {
  for pid in $(jobs -pr); do kill -INT "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT

ros2 run swarm_network_emulator network_emulator --scenario "$SCENARIO" >"$RUN_DIR/network.log" 2>&1 &
agent_pids=()
for id in 1 2 3 4 5; do
  ros2 run swarm_drone_agent drone_agent --drone-id "$id" >"$RUN_DIR/drone-$id.log" 2>&1 &
  agent_pids+=("$!")
done
ros2 run swarm_order_service order_service --scenario "$SCENARIO" >"$RUN_DIR/orders.log" 2>&1 &

check_agent_logs() {
  local failed=0
  for id in 1 2 3 4 5; do
    local log="$RUN_DIR/drone-$id.log"
    if ! kill -0 "${agent_pids[$((id - 1))]}" 2>/dev/null; then
      echo "FAIL: drone agent $id exited; last log lines:"
      tail -n 30 "$log"
      failed=1
    elif grep -qiE 'Traceback|ValueError:|Exception:|process has died|fatal error' "$log"; then
      echo "FAIL: drone agent $id crashed; failing log lines:"
      grep -niE -C 2 'Traceback|ValueError:|Exception:|process has died|fatal error' "$log" || true
      failed=1
    fi
  done
  if (( failed )); then exit 1; fi
}

for _ in $(seq 1 30); do
  if ros2 service list | grep -qx /sim/fault; then break; fi
  sleep 1
done
if ! ros2 service list | grep -qx /sim/fault; then
  echo "FAIL: /sim/fault did not become available"
  exit 1
fi

sleep 3
check_agent_logs
if ros2 service call /sim/fault swarm_msgs/srv/Fault "{action: fail, drone_id: 5, group_a: [], group_b: []}" | grep -qiE 'accepted[=:] *true'; then
  echo "PASS: drone failure injected"
else
  echo "FAIL: drone failure injection"
  exit 1
fi
sleep 7
check_agent_logs
if grep -q 'Detected failure of drone 5' "$RUN_DIR"/drone-*.log; then
  echo "PASS: heartbeat failure detection"
else
  echo "FAIL: heartbeat failure detection"
  exit 1
fi

if ros2 service call /sim/fault swarm_msgs/srv/Fault "{action: split, drone_id: 0, group_a: [1, 2], group_b: [3, 4, 5]}" | grep -qiE 'accepted[=:] *true' && grep -q 'network split applied' "$RUN_DIR/network.log"; then
  echo "PASS: network split"
else
  echo "FAIL: network split"
  exit 1
fi
check_agent_logs
if ros2 service call /sim/fault swarm_msgs/srv/Fault "{action: reconnect, drone_id: 0, group_a: [], group_b: []}" | grep -qiE 'accepted[=:] *true' && grep -q 'network reconnected' "$RUN_DIR/network.log"; then
  echo "PASS: network reconnect"
else
  echo "FAIL: network reconnect"
  exit 1
fi
check_agent_logs
