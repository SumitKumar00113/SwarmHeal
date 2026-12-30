# Step 5: simulated battery and energy model

These results and models describe **simulated battery behaviour only**. They are not measurements of physical drones.

## R7 route energy gate

`swarm_core.energy.EnergyModel` estimates battery percentage for the full route from current position to pickup, to drop-off, and back to the configured depot. It includes payload, wind speed, the route's alignment with wind direction, battery capacity, and deterministic seeded Gaussian noise. `Agent` does not emit a bid when the estimate would leave less than the configured safety reserve. The default reserve is 20 percent. Orders can provide `payload_kg` (default 0).

## R8 dataset and evaluation

`tools/ai-training/dataset.py` produces deterministic samples grouped by run seed. `train.py` fits `HistGradientBoostingRegressor` on whole training runs and fits the distance-only linear formula on those same training samples. It saves the HGBR artifact and the formula coefficients with joblib. `evaluate.py` rejects overlapping test seeds and reports test-set MAE in battery percentage points and unsafe job acceptances for both estimators. Unsafe acceptance means an estimator predicts a route fits the battery minus reserve, but simulated actual use exceeds that available energy. The HGBR is selected only when its MAE is lower and its unsafe-acceptance count is no higher than the distance-only formula.

## Recorded held-out evaluation

The evaluation was run in WSL Ubuntu 24.04 on unseen run seeds 9000-9099. The full suite reported 34 passing tests. On the held-out evaluation, HGBR achieved 0.95 battery-percentage-point MAE and 18 unsafe job acceptances. The distance-only formula achieved 12.99 MAE and 194 unsafe job acceptances. HGBR is the selected estimator because both its MAE and unsafe-acceptance count are lower.

| Estimator | MAE (battery percentage points) | Unsafe job acceptances |
| --- | ---: | ---: |
| HistGradientBoostingRegressor | 0.95 | 18 |
| Distance-only formula | 12.99 | 194 |

The runtime agent now predicts complete-route energy through `swarm_core.predictor`. The ROS agent loads the joblib artifact from `SWARM_ENERGY_MODEL` (default: `tools/ai-training/models/energy_hgbr.joblib` in a source checkout) and retains the artifact's fitted distance-only coefficients as an inference fallback. If the artifact cannot be loaded, it logs a warning and uses the simple distance formula. The 20% battery reserve remains the default bid gate. `EnergyModel` is kept for simulated actual battery use and dataset target generation; it is not the agent's predictor.

The generated CSV dataset and joblib model are local artifacts and should not be committed. They are ignored in `.gitignore`; because they were tracked previously, they also need to be removed from the Git index while preserving the local files.

## WSL commands

From the repository root:

```bash
source ~/swarmheal_venv/bin/activate
python -m pip install -r tools/ai-training/requirements.txt
export PYTHONPATH="$PWD/libs/swarm_core:$PWD/tools/ai-training:$PWD/tools/sim2d${PYTHONPATH:+:$PYTHONPATH}"
pytest -q
python tools/ai-training/dataset.py --output tools/ai-training/data/energy_samples.csv
python tools/ai-training/train.py --output tools/ai-training/models/energy_hgbr.joblib --train-start 1000 --train-runs 200 --samples-per-run 32
python tools/ai-training/evaluate.py tools/ai-training/models/energy_hgbr.joblib --test-start 9000 --test-runs 100
```

Training runs use seeds 1000-1199. Evaluation runs use unseen seeds 9000-9099. The generated dataset has 6,400 training samples and the evaluation set has 3,200 samples.
