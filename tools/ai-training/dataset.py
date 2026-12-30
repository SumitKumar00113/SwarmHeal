"""Generate seeded, whole-run split data for simulated route energy."""

from __future__ import annotations

import random
import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from swarm_core.energy import EnergyModel

FEATURE_NAMES = ("distance_m", "payload_kg", "wind_speed_mps", "wind_projection_mps_m")
DEFAULT_RESERVE_PERCENT = 20.0


@dataclass(frozen=True, slots=True)
class EnergySample:
    run_seed: int
    features: tuple[float, float, float, float]
    battery_percent: float
    reserve_percent: float
    energy_percent: float


def generate_dataset(
    run_seeds: Iterable[int],
    *,
    samples_per_run: int = 32,
    model: EnergyModel | None = None,
    reserve_percent: float = DEFAULT_RESERVE_PERCENT,
) -> list[EnergySample]:
    """Create deterministic route samples; all samples retain their run seed."""
    if samples_per_run < 1:
        raise ValueError("samples_per_run must be positive")
    if not 0.0 <= reserve_percent <= 100.0:
        raise ValueError("reserve must be between 0 and 100 percent")
    energy = model or EnergyModel()
    samples: list[EnergySample] = []
    for run_seed in run_seeds:
        rng = random.Random(run_seed)
        for index in range(samples_per_run):
            start = (rng.uniform(-500.0, 500.0), rng.uniform(-500.0, 500.0))
            pickup = (rng.uniform(-500.0, 500.0), rng.uniform(-500.0, 500.0))
            drop = (rng.uniform(-500.0, 500.0), rng.uniform(-500.0, 500.0))
            depot = (0.0, 0.0)
            payload = rng.uniform(0.0, 5.0)
            wind_speed = rng.uniform(0.0, 15.0)
            wind_direction = rng.uniform(-3.141592653589793, 3.141592653589793)
            battery = rng.uniform(15.0, 100.0)
            features = energy.route_features(
                start, pickup, drop, depot, payload, wind_speed, wind_direction
            )
            consumption = energy.route_energy_percent(
                start,
                pickup,
                drop,
                depot,
                payload,
                wind_speed,
                wind_direction,
                noise_seed=run_seed * 100_003 + index,
            )
            samples.append(
                EnergySample(run_seed, features, battery, reserve_percent, consumption)
            )
    return samples


def write_dataset(
    output: str | Path,
    *,
    run_seeds: Iterable[int],
    samples_per_run: int = 32,
) -> int:
    samples = generate_dataset(run_seeds, samples_per_run=samples_per_run)
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("run_seed", *FEATURE_NAMES, "battery_percent", "reserve_percent", "energy_percent"))
        for sample in samples:
            writer.writerow(
                (
                    sample.run_seed,
                    *sample.features,
                    sample.battery_percent,
                    sample.reserve_percent,
                    sample.energy_percent,
                )
            )
    return len(samples)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "data" / "energy_samples.csv")
    parser.add_argument("--seed-start", type=int, default=1000)
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--samples-per-run", type=int, default=32)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    count = write_dataset(
        args.output,
        run_seeds=range(args.seed_start, args.seed_start + args.runs),
        samples_per_run=args.samples_per_run,
    )
    print(f"wrote {count} samples from {args.runs} whole runs to {args.output}")


if __name__ == "__main__":
    main()
