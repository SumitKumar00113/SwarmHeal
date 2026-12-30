"""Heartbeat based membership and failed-drone job recovery."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable, Mapping

from .bidding import bid_cost
from .models import Claim, DroneState, Order


class MembershipTracker:
    def __init__(self, drone_ids: Iterable[int], heartbeat_timeout: float = 5.0) -> None:
        self.drone_ids = tuple(sorted(set(drone_ids)))
        if not self.drone_ids or any(i < 1 for i in self.drone_ids):
            raise ValueError("drone_ids must contain positive IDs")
        self.heartbeat_timeout = heartbeat_timeout
        self.last_seen: dict[int, float] = {}
        self.failed: set[int] = set()

    def heartbeat(self, drone_id: int, time: float) -> None:
        if drone_id not in self.drone_ids:
            raise ValueError("unknown drone")
        self.last_seen[drone_id] = time
        self.failed.discard(drone_id)

    def update(self, time: float) -> tuple[int, ...]:
        for drone_id in self.drone_ids:
            if drone_id not in self.last_seen or time - self.last_seen[drone_id] >= self.heartbeat_timeout:
                self.failed.add(drone_id)
        return tuple(sorted(self.failed))

    def rebid(self, claims: Iterable[Claim], orders: Mapping[str, Order], states: Mapping[int, DroneState]) -> tuple[Claim, ...]:
        """Reassign failed owners' unpicked jobs by route cost, then drone ID."""
        active = [state for did, state in states.items() if did not in self.failed]
        replacements = []
        for claim in claims:
            if claim.owner not in self.failed or claim.picked_up:
                continue
            order = orders[claim.order_id]
            if not active:
                continue
            winner = min(active, key=lambda state: (bid_cost(order, state), state.drone_id))
            replacements.append(Claim(claim.order_id, winner.drone_id, claim.version + 1, False))
        return tuple(replacements)

