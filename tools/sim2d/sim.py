"""Seeded, ideal-network 2D auction simulation for five independent agents."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from dataclasses import asdict, dataclass
from math import dist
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
    failure_detections: tuple[tuple[int, float], ...] = ()
    message_loss_rate: float = 0.0
    messages_dropped: int = 0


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
    message_loss_rate: float = 0.0,
    silent_drone_ids: Iterable[int] = (),
) -> SimulationResult:
    if max_message_delay < 0.0 or not 0.0 <= message_loss_rate <= 1.0:
        raise ValueError("message delay or loss rate is invalid")
    silent = tuple(sorted(set(silent_drone_ids)))
    if any(drone_id not in DRONE_IDS for drone_id in silent):
        raise ValueError("silent_drone_ids must be from 1 through 5")
    active_ids = tuple(drone_id for drone_id in DRONE_IDS if drone_id not in silent)
    if not active_ids:
        raise ValueError("at least one agent must be active")

    rng = random.Random(seed ^ 0x5A17)
    delay_rng = random.Random(seed ^ 0xD31A)
    loss_rng = random.Random(seed ^ 0x1055)
    messages_dropped = 0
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
                if loss_rng.random() < message_loss_rate:
                    messages_dropped += 1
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

        claim_costs = {
            (order.order_id, drone_id): bid_cost(order, states[drone_id])
            for drone_id in {claim.owner for claim in claims}
        }
        merged = merge_claims(claims, claim_costs)
        if len(merged) != 1:
            raise RuntimeError(f"merge did not resolve {order.order_id} to one owner")
        assignments.append((order.order_id, merged[0].owner))

    return SimulationResult(
        seed=seed,
        bidding_window=bidding_window,
        silent_drone_ids=silent,
        orders=orders,
        assignments=tuple(assignments),
        goals=tuple((drone_id, last_goals[drone_id]) for drone_id in DRONE_IDS),
        pickups=tuple(order.order_id for order in orders),
        deliveries=tuple(order.order_id for order in orders),
        message_loss_rate=message_loss_rate,
        messages_dropped=messages_dropped,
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
        message_loss_rate=float(network.get("loss_rate", 0.0)),
        silent_drone_ids=tuple(scenario.get("silent_drone_ids", ())),
    )
    faults = scenario.get("faults", [])
    if not faults:
        return result
    # Fault times are simulated seconds. A drone is declared failed after its
    # last heartbeat has been absent for the configured timeout.
    tracker = MembershipTracker(DRONE_IDS, heartbeat_timeout=5.0)
    failed_id = int(faults[0].get("drone_id", 5))
    failure_time = float(faults[0].get("time", 5.0))
    for drone_id in DRONE_IDS:
        tracker.heartbeat(drone_id, failure_time if drone_id != failed_id else max(0.0, failure_time - 0.5))
    detection_time = max(0.0, failure_time - 0.5) + tracker.heartbeat_timeout
    tracker.update(detection_time)
    lost, assignments, wasted = [], [], 0
    completed_before_failure: list[tuple[str, int]] = []
    state_rng = random.Random(int(scenario["seed"]) ^ 0x5A17)
    states = {
        i: DroneState(i, (float(state_rng.randint(-15, 15)), float(state_rng.randint(-15, 15))))
        for i in DRONE_IDS
    }
    orders_by_id = {order.order_id: order for order in result.orders}
    live_result = run(
        seed=result.seed,
        order_count=len(result.orders),
        bidding_window=result.bidding_window,
        max_message_delay=float(network.get("max_message_delay", 0.0)),
        message_loss_rate=float(network.get("loss_rate", 0.0)),
        silent_drone_ids=(failed_id,),
    )
    live_owners = dict(live_result.assignments)
    speed = float(scenario.get("motion", {}).get("speed_mps", 10.0))
    if speed <= 0.0:
        raise ValueError("motion.speed_mps must be positive")
    zones_cfg = scenario.get("zones", {})
    waiting_limit = float(zones_cfg.get("waiting_limit", 4.0))
    split_fault = next((fault for fault in faults if fault.get("type") == "split_merge"), {})
    split_start = float(split_fault.get("start", failure_time))
    split_end = float(split_fault.get("end", split_start + waiting_limit))
    claims = []
    original_owners = dict(result.assignments)
    for order in result.orders:
        original_owner = original_owners[order.order_id]
        close_time = order.created_at + result.bidding_window
        owner = original_owner if close_time < detection_time else live_owners[order.order_id]
        if original_owner == failed_id and close_time < detection_time:
            to_pickup = dist(states[failed_id].position, order.pickup) / speed
            to_drop = dist(order.pickup, order.drop) / speed
            picked_by_failure = close_time + to_pickup <= failure_time
            delivered_by_failure = close_time + to_pickup + to_drop <= failure_time
            if picked_by_failure and not delivered_by_failure:
                lost.append(order.order_id)
                wasted += 1
                continue
            if delivered_by_failure:
                completed_before_failure.append((order.order_id, failed_id))
                claims.append(Claim(order.order_id, failed_id, picked_up=True))
                continue
            if not picked_by_failure and close_time < failure_time:
                wasted += 1
            claim = Claim(order.order_id, failed_id, picked_up=picked_by_failure)
            claims.append(claim)
        else:
            pickup_time = close_time + dist(states[owner].position, order.pickup) / speed
            claims.append(Claim(order.order_id, owner, picked_up=pickup_time <= split_start))

    replacements = {
        claim.order_id: claim
        for claim in tracker.rebid(claims, orders_by_id, states)
    }
    for claim in claims:
        if claim.owner == failed_id:
            replacement = replacements.get(claim.order_id)
            if replacement is not None:
                assignments.append((claim.order_id, replacement.owner))
        else:
            assignments.append((claim.order_id, claim.owner))
    assignments.extend(completed_before_failure)
    # During a split, other zones can take an unpicked job after its waiting
    # limit. Merge then resolves concurrent claims by route cost and drone ID.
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
            waiting_since = max(split_start, order.created_at + result.bidding_window)
            if zones.accepts(drone_id, order, split_end, waiting_since):
                split_claims.append(Claim(order_id, drone_id))
                split_costs[(order_id, drone_id)] = bid_cost(order, states[drone_id])
    represented = {claim.order_id for claim in split_claims}
    # Work still waiting when the partition reconnects is reconsidered by all
    # live drones at merge, instead of disappearing with an empty local claim.
    for order_id, order in orders_by_id.items():
        if order_id in represented or order_id in lost:
            continue
        for drone_id in DRONE_IDS:
            if drone_id != failed_id:
                split_claims.append(Claim(order_id, drone_id))
                split_costs[(order_id, drone_id)] = bid_cost(order, states[drone_id])
    merged = merge_claims(split_claims, split_costs)
    assignments = [(claim.order_id, claim.owner) for claim in merged]
    completed = tuple(order_id for order_id, _ in assignments if order_id not in lost)
    return SimulationResult(
        seed=result.seed,
        bidding_window=result.bidding_window,
        silent_drone_ids=tuple(sorted(set(result.silent_drone_ids) | {failed_id})),
        orders=result.orders,
        assignments=tuple(assignments),
        goals=result.goals,
        pickups=tuple(order_id for order_id, _ in assignments) + tuple(lost),
        deliveries=completed,
        lost_parcels=tuple(lost),
        wasted_trips=wasted,
        failure_detections=((failed_id, detection_time),),
        message_loss_rate=result.message_loss_rate,
        messages_dropped=result.messages_dropped + live_result.messages_dropped,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=Path("scenarios/baseline.yaml"))
    args = parser.parse_args()
    result = run_scenario(args.scenario)
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
