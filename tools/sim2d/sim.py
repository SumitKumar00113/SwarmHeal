"""Seeded, ideal-network 2D auction simulation for five independent agents."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

from swarm_core import Agent, Bid, Claim, DroneState, Order, Point
from swarm_core import HomeZones, MembershipTracker, merge_claims, bid_cost

DRONE_IDS = (1, 2, 3, 4, 5)


@dataclass(frozen=True, slots=True)
class SimulationResult:
    seed: int
    bidding_window: float
    silent_drone_ids: tuple[int, ...]
    orders: tuple[Order, ...]
    assignments: tuple[tuple[str, int], ...]
    goals: tuple[tuple[int, Point | None], ...]
    pickups: tuple[str, ...] = ()
    deliveries: tuple[str, ...] = ()
    lost_parcels: tuple[str, ...] = ()
    wasted_trips: int = 0


def generate_orders(
    seed: int,
    count: int = 8,
    *,
    bidding_window: float = 5.0,
) -> tuple[Order, ...]:
    rng = random.Random(seed)
    orders = []
    for index in range(count):
        pickup = (float(rng.randint(-20, 20)), float(rng.randint(-20, 20)))
        drop = (float(rng.randint(-20, 20)), float(rng.randint(-20, 20)))
        orders.append(
            Order(
                f"order-{index + 1:03d}",
                pickup,
                drop,
                rng.randint(1, 3),
                created_at=float(index * 10),
                bidding_window=bidding_window,
            )
        )
    return tuple(orders)


def run(
    seed: int,
    order_count: int = 8,
    *,
    bidding_window: float = 5.0,
    max_message_delay: float = 0.0,
    silent_drone_ids: Iterable[int] = (),
) -> SimulationResult:
    if max_message_delay < 0.0:
        raise ValueError("max_message_delay must not be negative")
    silent = tuple(sorted(set(silent_drone_ids)))
    if any(drone_id not in DRONE_IDS for drone_id in silent):
        raise ValueError("silent_drone_ids must be from 1 through 5")
    active_ids = tuple(drone_id for drone_id in DRONE_IDS if drone_id not in silent)
    if not active_ids:
        raise ValueError("at least one agent must be active")

    rng = random.Random(seed ^ 0x5A17)
    delay_rng = random.Random(seed ^ 0xD31A)
    states = {
        drone_id: DroneState(
            drone_id=drone_id,
            position=(float(rng.randint(-15, 15)), float(rng.randint(-15, 15))),
        )
        for drone_id in DRONE_IDS
    }
    agents = {drone_id: Agent(drone_id) for drone_id in active_ids}
    orders = generate_orders(seed, order_count, bidding_window=bidding_window)
    assignments: list[tuple[str, int]] = []
    last_goals: dict[int, Point | None] = dict.fromkeys(DRONE_IDS)

    for order in orders:
        # An order starts one simulated-time window. Each process sees its own
        # local state, then publishes a bid; the simulator only routes messages.
        bids: dict[int, Bid] = {}
        for drone_id in active_ids:
            messages, _ = agents[drone_id].step(
                order.created_at,
                (order,),
                states[drone_id],
            )
            for message in messages:
                if isinstance(message, Bid) and message.order_id == order.order_id:
                    bids[drone_id] = message

        inboxes: dict[int, list[Bid]] = defaultdict(list)
        for sender_id in active_ids:
            for receiver_id in active_ids:
                if receiver_id == sender_id:
                    continue
                delay = delay_rng.uniform(0.0, max_message_delay)
                if delay <= order.bidding_window:
                    inboxes[receiver_id].append(bids[sender_id])

        close_time = order.created_at + order.bidding_window
        claims: list[Claim] = []
        for drone_id in active_ids:
            messages, goal = agents[drone_id].step(
                close_time,
                inboxes[drone_id],
                states[drone_id],
            )
            claims.extend(
                message
                for message in messages
                if isinstance(message, Claim) and message.order_id == order.order_id
            )
            if goal is not None:
                last_goals[drone_id] = goal

        owners = {claim.owner for claim in claims}
        if len(owners) != 1:
            raise RuntimeError(
                f"agents did not agree on one owner for {order.order_id}: {sorted(owners)}"
            )
        assignments.append((order.order_id, owners.pop()))

    return SimulationResult(
        seed=seed,
        bidding_window=bidding_window,
        silent_drone_ids=silent,
        orders=orders,
        assignments=tuple(assignments),
        goals=tuple((drone_id, last_goals[drone_id]) for drone_id in DRONE_IDS),
        pickups=tuple(order.order_id for order in orders),
        deliveries=tuple(order.order_id for order in orders),
    )


def load_scenario(path: str | Path) -> dict[str, Any]:
    """Load YAML scenario settings; PyYAML is needed only for the CLI path."""
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("install tools/sim2d/requirements.txt to load YAML scenarios") from exc

    with Path(path).open(encoding="utf-8") as stream:
        data = yaml.safe_load(stream)
    if not isinstance(data, dict):
        raise ValueError("scenario root must be a mapping")
    return data


def run_scenario(path: str | Path) -> SimulationResult:
    scenario = load_scenario(path)
    auction = scenario.get("auction", {})
    network = scenario.get("network", {})
    fleet = scenario.get("fleet", {})
    orders = scenario.get("orders", {})
    if fleet.get("drone_count", len(DRONE_IDS)) != len(DRONE_IDS):
        raise ValueError("step 2 sim2d currently runs exactly five drone slots")
    if not isinstance(orders, dict):
        raise ValueError("scenario orders must be a mapping with a count")
    result = run(
        seed=int(scenario["seed"]),
        order_count=int(orders.get("count", 8)),
        bidding_window=float(auction.get("bidding_window", 5.0)),
        max_message_delay=float(network.get("max_message_delay", 0.0)),
        silent_drone_ids=tuple(scenario.get("silent_drone_ids", ())),
    )
    faults = scenario.get("faults", [])
    if not faults:
        return result
    # Scenario faults are applied to the deterministic assignment trace. A
    # failed carrier loses its parcel; unpicked work is rebid to live drones.
    tracker = MembershipTracker(DRONE_IDS, heartbeat_timeout=5.0)
    failed_id = int(faults[0].get("drone_id", 5))
    failure_time = float(faults[0].get("time", 5.0))
    for drone_id in DRONE_IDS:
        tracker.heartbeat(drone_id, 0.0 if drone_id == failed_id else failure_time)
    tracker.update(failure_time)
    lost, assignments, wasted = [], [], 0
    state_rng = random.Random(int(scenario["seed"]))
    states = {i: DroneState(i, (float(state_rng.randint(-15, 15)), float(state_rng.randint(-15, 15)))) for i in DRONE_IDS}
    orders_by_id = {order.order_id: order for order in result.orders}
    # At failure time, an order whose auction has closed has reached pickup in
    # this 2D lifecycle. This gives the scenario a deterministic carrier-loss
    # case as well as unpicked work eligible for rebidding.
    claims = [
        Claim(order_id, owner, picked_up=orders_by_id[order_id].created_at + result.bidding_window <= failure_time)
        for order_id, owner in result.assignments
    ]
    replacements = {c.order_id: c for c in tracker.rebid(claims, orders_by_id, states)}
    for order_id, owner in result.assignments:
        if owner == failed_id:
            if order_id in replacements:
                assignments.append((order_id, replacements[order_id].owner))
                wasted += 1
            else:
                lost.append(order_id)
        else:
            assignments.append((order_id, owner))
    # During a split, other zones can take an unpicked job after its waiting
    # limit. Merge then resolves concurrent claims by route cost and drone ID.
    zones_cfg = scenario.get("zones", {})
    waiting_limit = float(zones_cfg.get("waiting_limit", 4.0))
    split_fault = next((fault for fault in faults if fault.get("type") == "split_merge"), {})
    split_start = float(split_fault.get("start", failure_time))
    split_end = float(split_fault.get("end", split_start + waiting_limit))
    zones = HomeZones({i: states[i].position for i in DRONE_IDS}, waiting_limit)
    picked_ids = {claim.order_id for claim in claims if claim.picked_up}
    split_claims = []
    split_costs = {}
    for order_id, owner in assignments:
        if order_id in picked_ids:
            claim = Claim(order_id, owner, picked_up=True)
            split_claims.append(claim)
            split_costs[(order_id, owner)] = bid_cost(orders_by_id[order_id], states[owner])
            continue
        order = orders_by_id[order_id]
        for drone_id in DRONE_IDS:
            if drone_id == failed_id:
                continue
            if zones.accepts(drone_id, order, split_end, split_start):
                split_claims.append(Claim(order_id, drone_id))
                split_costs[(order_id, drone_id)] = bid_cost(order, states[drone_id])
    merged = merge_claims(split_claims, split_costs)
    assignments = [(claim.order_id, claim.owner) for claim in merged]
    completed = tuple(order_id for order_id, _ in assignments if order_id not in lost)
    return SimulationResult(result.seed, result.bidding_window, result.silent_drone_ids, result.orders,
                            tuple(assignments), result.goals, tuple(orders_by_id), completed, tuple(lost), wasted)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=Path("scenarios/baseline.yaml"))
    args = parser.parse_args()
    result = run_scenario(args.scenario)
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
