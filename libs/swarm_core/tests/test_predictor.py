from swarm_core import Agent, Bid, DroneState, EnergyPredictor, Order
from swarm_core.predictor import DistanceFormulaPredictor, FEATURE_NAMES, load_energy_predictor


class FixedModel:
    def __init__(self, value: float) -> None:
        self.value = value

    def predict(self, rows):
        assert len(rows) == 1
        assert len(rows[0]) == 4
        return [self.value]


class BrokenModel:
    def predict(self, rows):
        raise RuntimeError("inference failed")


class FixedRoutePredictor:
    def __init__(self, value: float) -> None:
        self.value = value

    def predict_route(self, start, order, depot, wind_speed_mps, wind_direction_rad):
        return self.value


def test_agent_uses_injected_predictor_and_preserves_twenty_percent_reserve() -> None:
    order = Order("model-route", (10.0, 0.0), (20.0, 0.0))
    unsafe_agent = Agent(1, energy_predictor=FixedRoutePredictor(81.0))
    unsafe_messages, _ = unsafe_agent.step(0.0, (order,), DroneState(1, (0.0, 0.0), 100.0))
    assert not any(isinstance(message, Bid) for message in unsafe_messages)

    safe_agent = Agent(1, energy_predictor=FixedRoutePredictor(80.0))
    safe_messages, _ = safe_agent.step(0.0, (order,), DroneState(1, (0.0, 0.0), 100.0))
    assert any(isinstance(message, Bid) for message in safe_messages)


def test_agent_predicts_route_with_the_ros_nodes_three_dimensional_values() -> None:
    # order_service publishes three coordinates; DroneAgent.tick uses a 3D
    # position, and the ROS agent's depot must use that same dimension.
    order = Order(
        "ros-order-001",
        (-12.5, 7.25, 0.0),
        (4.0, -8.5, 0.0),
        priority=2,
        created_at=10.0,
        bidding_window=0.5,
    )
    agent = Agent(1, depot=(0.0, 0.0, 0.0))
    messages, _ = agent.step(
        10.0, (order,), DroneState(1, (3.0, 0.0, 0.0), 100.0)
    )
    assert any(isinstance(message, Bid) and message.order_id == order.order_id for message in messages)


def test_artifact_predictor_uses_hgbr_and_falls_back_to_distance_formula() -> None:
    predictor = EnergyPredictor.from_artifact(
        {
            "model": FixedModel(12.5),
            "feature_names": FEATURE_NAMES,
            "distance_formula_intercept": 1.5,
            "distance_formula_slope": 0.02,
        }
    )
    assert predictor.predict_features((100.0, 0.0, 0.0, 0.0)) == 12.5

    predictor.model = BrokenModel()
    assert predictor.predict_features((100.0, 0.0, 0.0, 0.0)) == 3.5


def test_loader_uses_formula_fallback_when_artifact_is_unavailable() -> None:
    predictor, reason = load_energy_predictor("missing-test-artifact.joblib")
    assert isinstance(predictor, DistanceFormulaPredictor)
    assert reason is not None and "missing-test-artifact.joblib" in reason

