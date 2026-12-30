"""Seeded, ideal-network 2D auction simulation for five independent agents."""

from __future__ import annotations

import argparse
import heapq
import json
import random
from collections import defaultdict
from dataclasses import asdict, dataclass
from math import dist
from pathlib import Path
from typing import Any, Iterable

from swarm_core import Agent, DroneState, NetworkState, Order, Point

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
    detection_delays: tuple[tuple[int, float], ...] = ()
    eligible_unpicked_jobs: int = 0
    reassigned_jobs: int = 0
    reassigned_share: float | None = None
    claim_disagreements: int = 0


@dataclass(frozen=True, slots=True)
class ScenarioComparison:
    seed_count: int
    swarm_mean_wasted_trips: float
    plain_mean_wasted_trips: float
    swarm_total_wasted_trips: int
    plain_total_wasted_trips: int
    eligible_unpicked_jobs: int
    reassigned_jobs: int
    reassigned_share: float | None
    mean_detection_delay_s: float
    max_detection_delay_s: float
    swarm_claim_disagreements: int
    plain_claim_disagreements: int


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
    failure_time: float | None = None,
    failed_drone_id: int | None = None,
    split_start: float | None = None,
    split_end: float | None = None,
    enable_failure_recovery: bool = True,
    enable_zones: bool = True,
    speed_mps: float = 10.0,
    waiting_limit: float = 4.0,
) -> SimulationResult:
    if max_message_delay < 0.0 or not 0.0 <= message_loss_rate <= 1.0 or speed_mps <= 0.0 or waiting_limit <= 0.0:
        raise ValueError("message delay or loss rate is invalid")
    silent = tuple(sorted(set(silent_drone_ids)))
    if any(drone_id not in DRONE_IDS for drone_id in silent):
        raise ValueError("silent_drone_ids must be from 1 through 5")
    active_ids = tuple(drone_id for drone_id in DRONE_IDS if drone_id not in silent)
    if not active_ids:
        raise ValueError("at least one agent must be active")

    if failure_time is not None and (failed_drone_id not in DRONE_IDS or failure_time < 0):
        raise ValueError("failure_time requires a valid failed_drone_id")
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
    centers = {drone_id: states[drone_id].position for drone_id in DRONE_IDS}
    agents = {
        drone_id: Agent(
            drone_id,
            fleet_ids=DRONE_IDS,
            home_zones=centers if enable_zones else None,
            waiting_limit=waiting_limit,
            enable_failure_recovery=enable_failure_recovery,
        )
        for drone_id in active_ids
    }
    orders = generate_orders(seed, order_count, bidding_window=bidding_window)
    last_goals: dict[int, Point | None] = dict.fromkeys(DRONE_IDS)
    inboxes: dict[int, list[object]] = defaultdict(list)
    queue: list[tuple[float, int, int, object]] = []
    sequence = 0
    flight_state: dict[tuple[str, int], dict[str, float | bool]] = {}
    delivered: set[str] = set()
    lost: set[str] = set()
    wasted_flights: set[tuple[str, int]] = set()
    eligible_at_failure: set[str] = set()
    failure_snapshot_taken = False
    emitted_network_states: set[tuple[bool, float]] = set()
    split_groups = (tuple(DRONE_IDS[:3]), tuple(DRONE_IDS[3:]))
    max_created = max((order.created_at for order in orders), default=0.0)
    end_time = max(
        max_created + bidding_window + 3.0,
        (split_end or 0.0) + 3.0,
        (failure_time + 8.0) if failure_time is not None else 0.0,
    )

    def split_active(now: float) -> bool:
        return split_start is not None and split_end is not None and split_start <= now < split_end

    def route(sender_id: int, message: object, now: float, *, control: bool = False) -> None:
        nonlocal sequence, messages_dropped
        for receiver_id in active_ids:
            if receiver_id == sender_id or (failure_time is not None and receiver_id == failed_drone_id and now >= failure_time):
                continue
            if not control and sender_id > 0 and split_active(now):
                sender_group = next((g for g in split_groups if sender_id in g), ())
                receiver_group = next((g for g in split_groups if receiver_id in g), ())
                if sender_group != receiver_group:
                    continue
            if loss_rng.random() < message_loss_rate:
                messages_dropped += 1
                continue
            delay = delay_rng.uniform(0.0, max_message_delay)
            sequence += 1
            heapq.heappush(queue, (now + delay, sequence, receiver_id, message))

    def send_network_state(now: float, is_split: bool) -> None:
        state = NetworkState(is_split, now, split_groups if is_split else ())
        route(0, state, now, control=True)

    order_index = 0
    tick = 0.25
    for step in range(int(end_time / tick) + 1):
        now = step * tick
        while queue and queue[0][0] <= now:
            _, _, receiver, message = heapq.heappop(queue)
            inboxes[receiver].append(message)

        if split_start is not None and now >= split_start and (True, split_start) not in emitted_network_states:
            send_network_state(now, True)
            emitted_network_states.add((True, split_start))
        if split_end is not None and now >= split_end and (False, split_end) not in emitted_network_states:
            send_network_state(now, False)
            emitted_network_states.add((False, split_end))

        while order_index < len(orders) and orders[order_index].created_at <= now:
            order = orders[order_index]
            for receiver_id in active_ids:
                inboxes[receiver_id].append(order)
            order_index += 1

        # Claims are exchanged only through queued agent-to-agent messages.
        for drone_id in active_ids:
            if failure_time is not None and drone_id == failed_drone_id and now >= failure_time:
                continue
            outgoing, goal = agents[drone_id].step(now, inboxes.pop(drone_id, ()), states[drone_id])
            if goal is not None:
                last_goals[drone_id] = goal
            for message in outgoing:
                route(drone_id, message, now)

        if failure_time is not None and not failure_snapshot_taken and now >= failure_time:
            for agent in agents.values():
                for claim in agent.accepted_claims.values():
                    if claim.owner != failed_drone_id or claim.lost:
                        continue
                    if claim.picked_up:
                        if claim.order_id not in delivered:
                            lost.add(claim.order_id)
                    else:
                        eligible_at_failure.add(claim.order_id)
            failure_snapshot_taken = True

        # Simulated pickup/delivery follows each agent's own current claim.
        for drone_id, agent in agents.items():
            if failure_time is not None and drone_id == failed_drone_id and now >= failure_time:
                continue
            for order_id, claim in agent.accepted_claims.items():
                if claim.owner != drone_id or claim.lost or order_id in delivered or order_id in lost:
                    continue
                order = next((item for item in orders if item.order_id == order_id), None)
                if order is None:
                    continue
                flight_key = (order_id, drone_id)
                if flight_key not in flight_state:
                    pickup_at = now + dist(states[drone_id].position, order.pickup) / speed_mps
                    flight_state[flight_key] = {"pickup_at": pickup_at, "picked": False}
                flight = flight_state[flight_key]
                if now >= float(flight["pickup_at"]) and not bool(flight["picked"]):
                    picked_claim = agent.mark_picked_up(order_id)
                    if picked_claim is not None:
                        flight["picked"] = True
                        flight["delivery_at"] = now + dist(order.pickup, order.drop) / speed_mps
                        route(drone_id, picked_claim, now)
                if bool(flight["picked"]) and now >= float(flight.get("delivery_at", float("inf"))):
                    delivered.add(order_id)

        # If a flight owner loses its claim before pickup, that trip is wasted.
        for flight_key, flight in flight_state.items():
            order_id, drone_id = flight_key
            current = agents[drone_id].accepted_claims.get(order_id)
            failed_carrier = failure_time is not None and drone_id == failed_drone_id and now >= failure_time
            if (current is None or current.owner != drone_id or current.lost or failed_carrier):
                if not bool(flight["picked"]):
                    wasted_flights.add(flight_key)
                elif order_id not in delivered and (current is None or current.lost or failed_carrier):
                    wasted_flights.add(flight_key)

    # Run a final few delivery/claim ticks through the same agent message path.
    final_owners: dict[str, set[int]] = defaultdict(set)
    lost.update(
        claim.order_id
        for agent in agents.values()
        for claim in agent.accepted_claims.values()
        if claim.lost
    )
    for agent in agents.values():
        for order_id, claim in agent.accepted_claims.items():
            final_owners[order_id].add(claim.owner)
    disagreements = sum(len(owners) > 1 for owners in final_owners.values())
    assignments = tuple(
        (order_id, next(iter(owners)))
        for order_id, owners in sorted(final_owners.items())
        if len(owners) == 1 and order_id not in lost
    )
    delays = tuple(
        (agent.drone_id, detected_at - failure_time)
        for agent in agents.values()
        for detected_failed_id, detected_at in agent.failure_detections.items()
        if failure_time is not None and detected_failed_id == failed_drone_id
    )
    reassigned_ids = set().union(*(agent.reassigned_order_ids for agent in agents.values()))
    reassigned = sum(
        order_id in reassigned_ids
        and len(final_owners.get(order_id, ())) == 1
        and next(iter(final_owners[order_id])) != failed_drone_id
        for order_id in eligible_at_failure
    )
    share = reassigned / len(eligible_at_failure) if eligible_at_failure else 0.0
    return SimulationResult(
        seed=seed,
        bidding_window=bidding_window,
        silent_drone_ids=tuple(sorted(set(silent) | ({failed_drone_id} if failure_time is not None else set()))),
        orders=orders,
        assignments=assignments,
        goals=tuple((drone_id, last_goals[drone_id]) for drone_id in DRONE_IDS),
        pickups=tuple(
            sorted(
                {
                    order_id
                    for (order_id, _drone_id), flight in flight_state.items()
                    if bool(flight.get("picked"))
                }
            )
        ),
        deliveries=tuple(sorted(delivered)),
        lost_parcels=tuple(sorted(lost)),
        wasted_trips=len(wasted_flights),
        failure_detections=tuple(sorted({(failed_drone_id, failure_time + delay) for _, delay in delays})) if delays and failed_drone_id is not None else (),
        message_loss_rate=message_loss_rate,
        messages_dropped=messages_dropped,
        detection_delays=delays,
        eligible_unpicked_jobs=len(eligible_at_failure),
        reassigned_jobs=reassigned,
        reassigned_share=share if eligible_at_failure else None,
        claim_disagreements=disagreements,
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


def run_scenario(
    path: str | Path,
    *,
    algorithm: str = "swarm",
    seed_override: int | None = None,
) -> SimulationResult:
    if algorithm not in {"swarm", "plain"}:
        raise ValueError("algorithm must be 'swarm' or 'plain'")
    scenario = load_scenario(path)
    auction = scenario.get("auction", {})
    network = scenario.get("network", {})
    fleet = scenario.get("fleet", {})
    orders = scenario.get("orders", {})
    if fleet.get("drone_count", len(DRONE_IDS)) != len(DRONE_IDS):
        raise ValueError("sim2d currently runs exactly five drone slots")
    if not isinstance(orders, dict):
        raise ValueError("scenario orders must be a mapping with a count")
    faults = scenario.get("faults", ())
    failure = next((fault for fault in faults if fault.get("type") == "failure"), {})
    split = next((fault for fault in faults if fault.get("type") == "split_merge"), {})
    zones = scenario.get("zones", {})
    return run(
        seed=int(scenario["seed"] if seed_override is None else seed_override),
        order_count=int(orders.get("count", 8)),
        bidding_window=float(auction.get("bidding_window", 5.0)),
        max_message_delay=float(network.get("max_message_delay", 0.0)),
        message_loss_rate=float(network.get("loss_rate", 0.0)),
        silent_drone_ids=tuple(scenario.get("silent_drone_ids", ())),
        failure_time=float(failure["time"]) if failure else None,
        failed_drone_id=int(failure.get("drone_id", 5)) if failure else None,
        split_start=float(split["start"]) if split else None,
        split_end=float(split["end"]) if split else None,
        enable_failure_recovery=algorithm == "swarm",
        enable_zones=algorithm == "swarm",
        speed_mps=float(scenario.get("motion", {}).get("speed_mps", 10.0)),
        waiting_limit=float(zones.get("waiting_limit", 4.0)),
    )


def compare_scenarios(
    path: str | Path,
    *,
    seed_count: int = 100,
    start_seed: int | None = None,
) -> ScenarioComparison:
    if seed_count < 1:
        raise ValueError("seed_count must be positive")
    base_seed = int(load_scenario(path)["seed"])
    first_seed = base_seed if start_seed is None else start_seed
    swarm_results = [
        run_scenario(path, algorithm="swarm", seed_override=seed)
        for seed in range(first_seed, first_seed + seed_count)
    ]
    plain_results = [
        run_scenario(path, algorithm="plain", seed_override=seed)
        for seed in range(first_seed, first_seed + seed_count)
    ]
    delays = [delay for result in swarm_results for _, delay in result.detection_delays]
    eligible = sum(result.eligible_unpicked_jobs for result in swarm_results)
    reassigned = sum(result.reassigned_jobs for result in swarm_results)
    swarm_waste = sum(result.wasted_trips for result in swarm_results)
    plain_waste = sum(result.wasted_trips for result in plain_results)
    return ScenarioComparison(
        seed_count=seed_count,
        swarm_mean_wasted_trips=swarm_waste / seed_count,
        plain_mean_wasted_trips=plain_waste / seed_count,
        swarm_total_wasted_trips=swarm_waste,
        plain_total_wasted_trips=plain_waste,
        eligible_unpicked_jobs=eligible,
        reassigned_jobs=reassigned,
        reassigned_share=reassigned / eligible if eligible else None,
        mean_detection_delay_s=sum(delays) / len(delays) if delays else 0.0,
        max_detection_delay_s=max(delays, default=0.0),
        swarm_claim_disagreements=sum(result.claim_disagreements for result in swarm_results),
        plain_claim_disagreements=sum(result.claim_disagreements for result in plain_results),
    )

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=Path("scenarios/baseline.yaml"))
    parser.add_argument("--compare-seeds", type=int, default=0)
    args = parser.parse_args()
    result = (
        compare_scenarios(args.scenario, seed_count=args.compare_seeds)
        if args.compare_seeds
        else run_scenario(args.scenario)
    )
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
