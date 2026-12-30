from pathlib import Path

from sim import run_scenario


def test_seeded_failure_split_scenario_reports_delivery_loss_and_waste() -> None:
    path = Path(__file__).parents[3] / "scenarios" / "step4-r5-r6.yaml"
    first = run_scenario(path)
    second = run_scenario(path)
    assert first == second
    assert len(first.pickups) == 12
    assert set(first.deliveries).isdisjoint(first.lost_parcels)
    assert first.wasted_trips > 0
    assert first.lost_parcels
    assert len(first.assignments) + len(first.lost_parcels) == 12
    assert first.failure_detections == ((5, 9.5),)
    assert first.message_loss_rate == 0.0
    assert first.messages_dropped == 0
