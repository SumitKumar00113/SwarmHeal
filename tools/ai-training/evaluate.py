"""Evaluate HGBR against a training-fit distance-only energy formula."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib

from dataset import generate_dataset


def evaluate(model_path: str | Path, *, test_seeds: range = range(9000, 9100)) -> dict[str, object]:
    artifact = joblib.load(model_path)
    if set(test_seeds).intersection(artifact["train_seeds"]):
        raise ValueError("test run seeds must be unseen during training")
    if len(test_seeds) == 0:
        raise ValueError("test_seeds must not be empty")
    samples = generate_dataset(test_seeds, samples_per_run=artifact["samples_per_run"])
    features = [sample.features for sample in samples]
    actual = [sample.energy_percent for sample in samples]
    predicted_ml = artifact["model"].predict(features)
    intercept = float(artifact["distance_formula_intercept"])
    slope = float(artifact["distance_formula_slope"])
    predicted_formula = [intercept + slope * row[0] for row in features]

    def mae(predictions: list[float]) -> float:
        return sum(abs(prediction - target) for prediction, target in zip(predictions, actual)) / len(actual)

    def acceptance_details(predictions: list[float]) -> tuple[int, int, list[dict[str, float]]]:
        accepted = 0
        unsafe = 0
        first_5_unsafe: list[dict[str, float]] = []
        for prediction, target, sample in zip(predictions, actual, samples):
            is_accepted = prediction <= sample.battery_percent - sample.reserve_percent
            is_unsafe = is_accepted and target > sample.battery_percent - sample.reserve_percent
            accepted += int(is_accepted)
            unsafe += int(is_unsafe)
            if is_unsafe and len(first_5_unsafe) < 5:
                first_5_unsafe.append(
                    {
                        "payload_kg": float(sample.features[1]),
                        "wind_speed_mps": float(sample.features[2]),
                        "distance_m": float(sample.features[0]),
                        "actual_battery_used_percent": float(target),
                    }
                )
        return accepted, unsafe, first_5_unsafe

    ml_mae = float(mae(list(predicted_ml)))
    formula_mae = float(mae(predicted_formula))
    ml_predictions = [float(prediction) for prediction in predicted_ml]
    ml_accepted, ml_unsafe, ml_first_5_unsafe = acceptance_details(ml_predictions)
    formula_accepted, formula_unsafe, formula_first_5_unsafe = acceptance_details(predicted_formula)
    result = {
        "train_runs": len(artifact["train_seeds"]),
        "test_runs": len(tuple(test_seeds)),
        "train_seeds": [min(artifact["train_seeds"]), max(artifact["train_seeds"])],
        "test_seeds": [min(test_seeds), max(test_seeds)],
        "test_samples": len(samples),
        "hist_gradient_boosting": {
            "mae_battery_percent": ml_mae,
            "unsafe_job_acceptances": ml_unsafe,
            "accepted_jobs": ml_accepted,
            "unsafe_rate": float(ml_unsafe / ml_accepted) if ml_accepted else 0.0,
            "first_5_unsafe": ml_first_5_unsafe,
        },
        "distance_only_formula": {
            "mae_battery_percent": formula_mae,
            "unsafe_job_acceptances": formula_unsafe,
            "accepted_jobs": formula_accepted,
            "unsafe_rate": float(formula_unsafe / formula_accepted) if formula_accepted else 0.0,
            "first_5_unsafe": formula_first_5_unsafe,
            "intercept": intercept,
            "slope_per_m": slope,
        },
        "selected_estimator": (
            "hist_gradient_boosting"
            if ml_mae < formula_mae and ml_unsafe <= formula_unsafe
            else "distance_only_formula"
        ),
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, nargs="?", default=Path(__file__).parent / "models" / "energy_hgbr.joblib")
    parser.add_argument("--test-start", type=int, default=9000)
    parser.add_argument("--test-runs", type=int, default=100)
    args = parser.parse_args()
    print(
        json.dumps(
            evaluate(args.model, test_seeds=range(args.test_start, args.test_start + args.test_runs)),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
