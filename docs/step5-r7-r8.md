# Step 5: simulated battery and energy model

These results and models describe **simulated battery behaviour only**. They are not measurements of physical drones.

## R7 route energy gate

`swarm_core.energy.EnergyModel` estimates battery percentage for the full route from current position to pickup, to drop-off, and back to the configured depot. It includes payload, wind speed, the route's alignment with wind direction, battery capacity, and deterministic seeded Gaussian noise. `Agent` does not emit a bid when the estimate would leave less than the configured safety reserve. The default reserve is 20 percent. Orders can provide `payload_kg` (default 0).

## R8 dataset and evaluation

`tools/ai-training/dataset.py` produces deterministic samples grouped by run seed. `train.py` fits `HistGradientBoostingRegressor` on whole training runs and fits the distance-only linear formula on those same training samples. It saves the HGBR artifact and the formula coefficients with joblib. `evaluate.py` rejects overlapping test seeds and reports test-set MAE in battery percentage points and unsafe job acceptances for both estimators. Unsafe acceptance means an estimator predicts a route fits the battery minus reserve, but simulated actual use exceeds that available energy. The HGBR is selected only when its MAE is lower and its unsafe-acceptance count is no higher than the distance-only formula.

The requested evaluation was not run in this Windows session: Application Control blocked NumPy's native extension when loaded from the workspace cache. No model improvement is claimed here. Run the commands below in WSL Ubuntu 24.04 with the requested virtual environment to produce the evaluation output.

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
