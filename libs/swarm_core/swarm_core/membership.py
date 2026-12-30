"""Heartbeat based membership and failed-drone job recovery."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping

from .bidding import bid_cost
from .models import Claim, DroneState, Order


class MembershipTracker:
    def __init__(self, drone_ids: Iterable[int], heartbeat_timeout: float = 5.0) -> None:
        self.drone_ids = tuple(sorted(set(drone_ids)))
        if not self.drone_ids or any(i < 1 for i in self.drone_ids):
            raise ValueError("drone_ids must contain positive IDs")
        if not math.isfinite(heartbeat_timeout) or heartbeat_timeout <= 0.0:
            raise ValueError("heartbeat_timeout must be finite and positive")
        self.heartbeat_timeout = heartbeat_timeout
        self.last_seen: dict[int, float] = {}
        self.failed: set[int] = set()

    def heartbeat(self, drone_id: int, time: float) -> None:
        if drone_id not in self.drone_ids:
            raise ValueError("unknown drone")
        if not math.isfinite(time) or time < 0.0:
            raise ValueError("heartbeat time must be finite and nonnegative")
        if time < self.last_seen.get(drone_id, float("-inf")):
            return
        self.last_seen[drone_id] = time
        self.failed.discard(drone_id)

    def update(self, time: float, *, ignored_ids: Iterable[int] = ()) -> tuple[int, ...]:
        if not math.isfinite(time) or time < 0.0:
            raise ValueError("update time must be finite and nonnegative")
        ignored = set(ignored_ids)
        for drone_id in self.drone_ids:
            if drone_id in ignored or drone_id in self.failed:
                continue
            self.last_seen.setdefault(drone_id, time)
            if time - self.last_seen[drone_id] >= self.heartbeat_timeout:
                self.failed.add(drone_id)
        return tuple(sorted(self.failed))

    def rebid(self, claims: Iterable[Claim], orders: Mapping[str, Order], states: Mapping[int, DroneState]) -> tuple[Claim, ...]:
        """Reassign failed owners' unpicked jobs by route cost, then drone ID."""
        active = [state for did, state in states.items() if did not in self.failed]
        replacements = []
        for claim in claims:
            if claim.owner not in self.failed or claim.picked_up or claim.lost:
                continue
            order = orders[claim.order_id]
            if not active:
                continue
            winner = min(active, key=lambda state: (bid_cost(order, state), state.drone_id))
            replacements.append(
                Claim(
                    claim.order_id,
                    winner.drone_id,
                    claim.version + 1,
                    False,
                    bid_cost(order, winner),
                )
            )
        return tuple(replacements)

