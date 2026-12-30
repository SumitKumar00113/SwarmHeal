"""Deterministic reconciliation of claims after a network split."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from .models import Claim


def merge_claims(claims: Iterable[Claim], costs: Mapping[tuple[str, int], float]) -> tuple[Claim, ...]:
    grouped: dict[str, list[Claim]] = {}
    for claim in claims:
        grouped.setdefault(claim.order_id, []).append(claim)
    merged = []
    for order_id, candidates in sorted(grouped.items()):
        lost = [claim for claim in candidates if claim.lost]
        if lost:
            winner = min(lost, key=lambda c: c.owner)
            merged.append(
                Claim(order_id, winner.owner, max(c.version for c in candidates) + 1,
                      winner.picked_up, winner.cost, lost=True)
            )
            continue
        picked = [claim for claim in candidates if claim.picked_up]
        if picked:
            winner = min(picked, key=lambda c: (c.version, c.owner))
        else:
            winner = min(candidates, key=lambda c: (costs[(order_id, c.owner)], c.owner))
        merged.append(Claim(order_id, winner.owner, max(c.version for c in candidates) + 1, winner.picked_up))
    return tuple(merged)

