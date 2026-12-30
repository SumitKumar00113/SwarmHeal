"""Seeded simulated battery-use estimates for route planning."""

from __future__ import annotations

import random
from dataclasses import dataclass
from math import atan2, cos, dist

from .models import Order, Point


@dataclass(frozen=True, slots=True)
class EnergyModel:
    """Simple physical energy estimate, expressed as battery percentage."""

    capacity_wh: float = 500.0
    base_wh_per_km: float = 120.0
    payload_wh_per_kg_km: float = 30.0
    cruise_speed_mps: float = 10.0
    noise_std_wh: float = 1.0

    def __post_init__(self) -> None:
        if min(self.capacity_wh, self.base_wh_per_km, self.cruise_speed_mps) <= 0.0:
            raise ValueError("energy capacity, base use, and cruise speed must be positive")
        if self.payload_wh_per_kg_km < 0.0 or self.noise_std_wh < 0.0:
            raise ValueError("payload use and noise must be nonnegative")

    def distance_km(self, start: Point, end: Point) -> float:
        if len(start) != len(end) or not start:
            raise ValueError("route points must have matching nonzero dimensions")
        return dist(start, end) / 1000.0

    def route_features(
        self,
        start: Point,
        pickup: Point,
        drop: Point,
        depot: Point,
        payload_kg: float,
        wind_speed_mps: float,
        wind_direction_rad: float,
    ) -> tuple[float, float, float, float]:
        """Features for a complete start-pickup-drop-depot route."""
        if payload_kg < 0.0 or wind_speed_mps < 0.0:
            raise ValueError("payload and wind speed must be nonnegative")
        legs = ((start, pickup), (pickup, drop), (drop, depot))
        distance_m = 0.0
        along_wind_mps_m = 0.0
        for first, second in legs:
            if len(first) != len(second) or not first:
                raise ValueError("route points must have matching nonzero dimensions")
            leg = dist(first, second)
            distance_m += leg
            if leg:
                angle = atan2(second[1] - first[1], second[0] - first[0])
                along_wind_mps_m += leg * wind_speed_mps * cos(angle - wind_direction_rad)
        return distance_m, payload_kg, wind_speed_mps, along_wind_mps_m

    def route_energy_percent(
        self,
        start: Point,
        pickup: Point,
        drop: Point,
        depot: Point,
        payload_kg: float,
        wind_speed_mps: float,
        wind_direction_rad: float,
        *,
        noise_seed: int,
    ) -> float:
        distance_m, payload, wind_speed, wind_projection = self.route_features(
            start, pickup, drop, depot, payload_kg, wind_speed_mps, wind_direction_rad
        )
        base_wh = distance_m / 1000.0 * (
            self.base_wh_per_km + payload * self.payload_wh_per_kg_km
        )
        alignment = wind_projection / distance_m if distance_m else 0.0
        # Direction is the direction the wind travels: tailwind saves energy.
        wind_factor = max(0.2, 1.0 - alignment / self.cruise_speed_mps)
        noise_wh = random.Random(noise_seed).gauss(0.0, self.noise_std_wh)
        return max(0.0, (base_wh * wind_factor + noise_wh) / self.capacity_wh * 100.0)

    def job_energy_percent(
        self,
        start: Point,
        order: Order,
        depot: Point,
        wind_speed_mps: float,
        wind_direction_rad: float,
        *,
        noise_seed: int,
    ) -> float:
        return self.route_energy_percent(
            start,
            order.pickup,
            order.drop,
            depot,
            order.payload_kg,
            wind_speed_mps,
            wind_direction_rad,
            noise_seed=noise_seed,
        )
