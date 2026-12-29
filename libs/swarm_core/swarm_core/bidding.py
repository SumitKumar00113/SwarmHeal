"""Deterministic route cost and winner selection."""

from __future__ import annotations

from math import dist
from collections.abc import Iterable

from .models import Bid, DroneState, Order


def bid_cost(order: Order, state: DroneState) -> float:
    """Return travel distance from this drone to pickup, then to drop-off."""
    if len(order.pickup) != len(state.position):
        raise ValueError("order and drone position dimensions must match")
    return dist(state.position, order.pickup) + dist(order.pickup, order.drop)


def make_bid(order: Order, state: DroneState, timestamp: float) -> Bid:
    return Bid(
        order_id=order.order_id,
        drone_id=state.drone_id,
        cost=bid_cost(order, state),
        timestamp=timestamp,
    )


def choose_winner(bids: Iterable[Bid]) -> Bid:
    """Choose the lowest-cost bid, breaking exact ties by ascending drone ID."""
    candidates = tuple(bids)
    if not candidates:
        raise ValueError("cannot choose a winner without bids")
    order_ids = {bid.order_id for bid in candidates}
    if len(order_ids) != 1:
        raise ValueError("all bids must refer to the same order")
    return min(candidates, key=lambda bid: (bid.cost, bid.drone_id))
