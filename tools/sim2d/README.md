# sim2d

The step 2 simulator creates seeded orders and five separate `Agent` instances. Each order has a simulated-time bidding window. The simulator routes local bids, with configured delays; each agent closes its auction at the deadline using the bids in its own inbox. No agent reads another drone's state or waits for a fleet-size count.

From the repository root, install `libs/swarm_core` and the simulator requirements into the active Python 3.12 environment, then run:

```bash
python tools/sim2d/sim.py --seed 1729 --orders 8
```

Or run from a scenario file with `python tools/sim2d/sim.py --scenario scenarios/baseline.yaml`.

The YAML scenario sets the seed, order count, bidding window, and maximum message delay. Each run prints the generated orders, agreed owner for each order, and each drone's last goal.
