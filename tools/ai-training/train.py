"""Train a simulated route-energy predictor and fit the distance-only baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
from sklearn.ensemble import HistGradientBoostingRegressor

from dataset import FEATURE_NAMES, generate_dataset


def fit_distance_formula(features: list[tuple[float, ...]], targets: list[float]) -> tuple[float, float]:
    """Fit energy = intercept + slope * distance using training rows only."""
    xs = [row[0] for row in features]
    count = len(xs)
    denominator = count * sum(value * value for value in xs) - sum(xs) ** 2
    slope = (
        (count * sum(x * y for x, y in zip(xs, targets)) - sum(xs) * sum(targets)) / denominator
        if denominator
        else 0.0
    )
    intercept = (sum(targets) - slope * sum(xs)) / count
    return intercept, slope


def train_model(
    output: str | Path,
    *,
    train_seeds: range = range(1000, 1200),
    samples_per_run: int = 32,
) -> dict[str, object]:
    if len(train_seeds) == 0:
        raise ValueError("train_seeds must not be empty")
    samples = generate_dataset(train_seeds, samples_per_run=samples_per_run)
    x = [sample.features for sample in samples]
    y = [sample.energy_percent for sample in samples]
    model = HistGradientBoostingRegressor(
        max_iter=180,
        learning_rate=0.08,
        max_leaf_nodes=15,
        l2_regularization=1.0,
        random_state=2026,
    )
    model.fit(x, y)
    formula = fit_distance_formula(x, y)
    artifact = {
        "model": model,
        "feature_names": FEATURE_NAMES,
        "train_seeds": tuple(train_seeds),
        "samples_per_run": samples_per_run,
        "distance_formula_intercept": formula[0],
        "distance_formula_slope": formula[1],
        "reserve_percent": 20.0,
    }
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, output_path)
    return {
        "model_path": str(output_path),
        "training_runs": len(tuple(train_seeds)),
        "training_samples": len(samples),
        "distance_formula_intercept": formula[0],
        "distance_formula_slope": formula[1],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "models" / "energy_hgbr.joblib")
    parser.add_argument("--train-start", type=int, default=1000)
    parser.add_argument("--train-runs", type=int, default=200)
    parser.add_argument("--samples-per-run", type=int, default=32)
    args = parser.parse_args()
    result = train_model(
        args.output,
        train_seeds=range(args.train_start, args.train_start + args.train_runs),
        samples_per_run=args.samples_per_run,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
