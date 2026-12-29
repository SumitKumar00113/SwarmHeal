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

DRONE_IDS = (1, 2, 3, 4, 5)


@dataclass(frozen=True, slots=True)
class SimulationResult:
    seed: int
    bidding_window: float
    silent_drone_ids: tuple[int, ...]
    orders: tuple[Order, ...]
    assignments: tuple[tuple[str, int], ...]
    goals: tuple[tuple[int, Point | None], ...]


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
    return run(
        seed=int(scenario["seed"]),
        order_count=int(orders.get("count", 8)),
        bidding_window=float(auction.get("bidding_window", 5.0)),
        max_message_delay=float(network.get("max_message_delay", 0.0)),
        silent_drone_ids=tuple(scenario.get("silent_drone_ids", ())),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=Path("scenarios/baseline.yaml"))
    args = parser.parse_args()
    result = run_scenario(args.scenario)
    print(json.dumps(asdict(result), indent=2))


if __name__ == "__main__":
    main()
