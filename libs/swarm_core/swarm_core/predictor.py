"""Runtime route-energy prediction used by agents before bidding.

The physical :class:`EnergyModel` remains the simulator's actual-use model.
This module only estimates consumption for an agent's bid-safety decision.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from math import atan2, cos, dist
from pathlib import Path
from typing import Protocol, Sequence

from .models import Order, Point

FEATURE_NAMES = ("distance_m", "payload_kg", "wind_speed_mps", "wind_projection_mps_m")
DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[3] / "tools" / "ai-training" / "models" / "energy_hgbr.joblib"


class RouteEnergyPredictor(Protocol):
    """Predict battery percentage used by a complete route."""

    def predict_route(
        self,
        start: Point,
        order: Order,
        depot: Point,
        wind_speed_mps: float,
        wind_direction_rad: float,
    ) -> float: ...


def route_features(
    start: Point,
    order: Order,
    depot: Point,
    wind_speed_mps: float,
    wind_direction_rad: float,
) -> tuple[float, float, float, float]:
    """Build the same feature vector used by tools/ai-training/dataset.py."""
    if wind_speed_mps < 0.0:
        raise ValueError("wind speed must be nonnegative")
    legs = ((start, order.pickup), (order.pickup, order.drop), (order.drop, depot))
    distance_m = 0.0
    wind_projection = 0.0
    for first, second in legs:
        if len(first) != len(second) or not first:
            raise ValueError("route points must have matching nonzero dimensions")
        leg = dist(first, second)
        distance_m += leg
        if leg:
            angle = atan2(second[1] - first[1], second[0] - first[0])
            wind_projection += leg * wind_speed_mps * cos(angle - wind_direction_rad)
    return distance_m, order.payload_kg, wind_speed_mps, wind_projection


@dataclass(frozen=True, slots=True)
class DistanceFormulaPredictor:
    """Simple distance-only fallback used when a trained artifact is absent."""

    intercept: float = 0.0
    slope_per_m: float = 0.027

    def predict_features(self, features: Sequence[float]) -> float:
        return self.intercept + self.slope_per_m * float(features[0])

    def predict_route(
        self,
        start: Point,
        order: Order,
        depot: Point,
        wind_speed_mps: float,
        wind_direction_rad: float,
    ) -> float:
        return self.predict_features(
            route_features(start, order, depot, wind_speed_mps, wind_direction_rad)
        )


@dataclass(slots=True)
class EnergyPredictor:
    """HGBR inference with the artifact's distance formula as a fallback."""

    model: object
    fallback: DistanceFormulaPredictor

    @classmethod
    def from_artifact(cls, artifact: dict[str, object]) -> "EnergyPredictor":
        if tuple(artifact.get("feature_names", ())) != FEATURE_NAMES:
            raise ValueError("energy model feature names do not match runtime features")
        model = artifact["model"]
        if not callable(getattr(model, "predict", None)):
            raise ValueError("energy model artifact has no predict method")
        return cls(
            model=model,
            fallback=DistanceFormulaPredictor(
                float(artifact["distance_formula_intercept"]),
                float(artifact["distance_formula_slope"]),
            ),
        )

    def predict_features(self, features: Sequence[float]) -> float:
        try:
            result = self.model.predict([list(features)])
            return float(result[0])
        except Exception:
            return self.fallback.predict_features(features)

    def predict_route(
        self,
        start: Point,
        order: Order,
        depot: Point,
        wind_speed_mps: float,
        wind_direction_rad: float,
    ) -> float:
        return self.predict_features(
            route_features(start, order, depot, wind_speed_mps, wind_direction_rad)
        )


def load_energy_predictor(
    model_path: str | Path | None = None,
) -> tuple[RouteEnergyPredictor, str | None]:
    """Load the trained joblib artifact, or return a distance-only fallback.

    The optional return value explains why fallback was selected, allowing the
    ROS wrapper to make artifact/dependency problems visible in its log.
    """
    configured_path = model_path or os.environ.get("SWARM_ENERGY_MODEL") or DEFAULT_MODEL_PATH
    try:
        import joblib

        artifact = joblib.load(configured_path)
        if not isinstance(artifact, dict):
            raise ValueError("energy model artifact must contain a dictionary")
        return EnergyPredictor.from_artifact(artifact), None
    except Exception as error:
        return DistanceFormulaPredictor(), f"{configured_path}: {error}"
