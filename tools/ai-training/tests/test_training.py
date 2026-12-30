import json

import pytest

pytest.importorskip("sklearn")

from evaluate import evaluate
from train import train_model


def test_training_saves_joblib_and_evaluates_only_unseen_runs(tmp_path) -> None:
    model_path = tmp_path / "energy.joblib"
    trained = train_model(model_path, train_seeds=range(20, 24), samples_per_run=4)
    result = evaluate(model_path, test_seeds=range(100, 102))

    assert trained["training_runs"] == 4
    assert model_path.is_file()
    json.dumps(result)
    assert result["train_seeds"] == [20, 23]
    assert result["test_seeds"] == [100, 101]
    assert result["selected_estimator"] in {"hist_gradient_boosting", "distance_only_formula"}
    for estimator in ("hist_gradient_boosting", "distance_only_formula"):
        metrics = result[estimator]
        assert metrics["unsafe_job_acceptances"] >= 0
        assert metrics["accepted_jobs"] >= metrics["unsafe_job_acceptances"]
        assert isinstance(metrics["accepted_jobs"], int)
        assert isinstance(metrics["unsafe_job_acceptances"], int)
        assert isinstance(metrics["unsafe_rate"], float)
        assert isinstance(metrics["first_5_unsafe"], list)
        assert metrics["unsafe_rate"] == pytest.approx(
            metrics["unsafe_job_acceptances"] / metrics["accepted_jobs"]
            if metrics["accepted_jobs"]
            else 0.0
        )
        assert len(metrics["first_5_unsafe"]) == min(5, metrics["unsafe_job_acceptances"])
        for unsafe in metrics["first_5_unsafe"]:
            assert set(unsafe) == {
                "payload_kg",
                "wind_speed_mps",
                "distance_m",
                "actual_battery_used_percent",
            }
            assert all(isinstance(value, float) for value in unsafe.values())
