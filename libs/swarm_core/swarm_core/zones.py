"""Home-zone routing and bounded waiting for disconnected groups."""

from __future__ import annotations

from collections.abc import Mapping
from math import dist

from .models import Order, Point


class HomeZones:
    def __init__(self, centers: Mapping[int, Point], waiting_limit: float = 20.0) -> None:
        if not centers or waiting_limit <= 0:
            raise ValueError("centers and a positive waiting_limit are required")
        self.centers = dict(centers)
        self.waiting_limit = waiting_limit

    def home(self, point: Point) -> int:
        return min(self.centers, key=lambda drone_id: (dist(point, self.centers[drone_id]), drone_id))

    def accepts(
        self,
        order: Order,
        time: float,
        unreachable_since: float,
        reachable_ids: set[int],
    ) -> bool:
        """Allow a rebid when this component covers home, or its wait expired."""
        return (
            self.home(order.pickup) in reachable_ids
            or time - unreachable_since >= self.waiting_limit
        )

