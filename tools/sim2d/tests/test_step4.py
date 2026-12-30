from pathlib import Path

from sim import compare_scenarios, run_scenario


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
    assert first.detection_delays
    measured_delays = {round(delay, 6) for _, delay in first.detection_delays}
    reported_delays = {round(detected_at - 5.0, 6) for _, detected_at in first.failure_detections}
    assert measured_delays <= reported_delays
    assert first.eligible_unpicked_jobs == 0
    assert first.reassigned_jobs == 0
    assert first.reassigned_share is None
    assert first.message_loss_rate == 0.0
    assert first.messages_dropped == 0


def test_plain_auction_baseline_uses_same_seed_and_split_fault() -> None:
    path = Path(__file__).parents[3] / "scenarios" / "step4-r5-r6.yaml"
    swarm = run_scenario(path, algorithm="swarm", seed_override=1731)
    plain = run_scenario(path, algorithm="plain", seed_override=1731)

    assert swarm.seed == plain.seed == 1731
    assert len(swarm.orders) == len(plain.orders) == 12
    assert swarm.message_loss_rate == plain.message_loss_rate


def test_plain_auction_has_no_split_caused_waste_without_claim_change() -> None:
    path = Path(__file__).parents[3] / "scenarios" / "step4-r5-r6.yaml"
    plain = run_scenario(path, algorithm="plain", seed_override=1731)

    assert plain.wasted_trips > 0
    assert dict(plain.wasted_trip_causes)["false failure detection during a split"] == 0


def test_split_detection_reassignment_labels_original_claim_waste() -> None:
    from sim import run

    result = run(
        seed=3,
        order_count=1,
        bidding_window=1.0,
        silent_drone_ids=(2, 3, 5),
        failure_time=5.0,
        failed_drone_id=1,
        split_start=4.0,
        split_end=14.0,
        enable_failure_recovery=True,
        enable_zones=False,
        speed_mps=1.0,
    )

    assert result.assignments == (("order-001", 4),)
    assert result.eligible_unpicked_jobs == 1
    assert result.reassigned_jobs == 1
    assert result.wasted_trips == 1
    assert dict(result.wasted_trip_causes)["false failure detection during a split"] == 1


def test_paired_scenario_comparison_reports_both_algorithms() -> None:
    path = Path(__file__).parents[3] / "scenarios" / "step4-r5-r6.yaml"
    comparison = compare_scenarios(path, seed_count=2, start_seed=2000)

    assert comparison.seed_count == 2
    assert comparison.swarm_mean_wasted_trips >= 0.0
    assert comparison.plain_mean_wasted_trips >= 0.0


def test_unpicked_failure_scenario_exercises_agent_rebid_share() -> None:
    path = Path(__file__).parents[1] / "scenarios" / "unpicked_failure.yaml"
    result = run_scenario(path)

    assert result.eligible_unpicked_jobs == 1
    assert result.reassigned_jobs == 1
    assert result.reassigned_share == 1.0
    assert result.assignments[0][1] != 5


def test_waiting_limit_controls_unpicked_failure_reassignment_delay() -> None:
    path = Path(__file__).parents[1] / "scenarios" / "unpicked_failure.yaml"
    short_wait = run_scenario(path, waiting_limit_override=10.0)
    long_wait = run_scenario(path, waiting_limit_override=20.0)

    assert short_wait.eligible_unpicked_jobs == long_wait.eligible_unpicked_jobs == 1
    assert short_wait.reassigned_jobs == long_wait.reassigned_jobs == 1
    assert short_wait.reassignment_delays == (("order-001", 14.5),)
    assert long_wait.reassignment_delays == (("order-001", 24.5),)
