from sim import run


def test_same_seed_produces_same_orders_assignments_and_goals() -> None:
    first = run(seed=1729, order_count=12)
    second = run(seed=1729, order_count=12)

    assert first == second


def test_simulation_has_five_agents_and_one_owner_per_order() -> None:
    result = run(seed=2026, order_count=10)

    assert len(result.goals) == 5
    assert len(result.assignments) == 10
    assert all(1 <= owner <= 5 for _, owner in result.assignments)


def test_orders_are_assigned_when_one_agent_is_silent_from_the_start() -> None:
    result = run(seed=2026, order_count=10, silent_drone_ids=(3,))

    assert len(result.assignments) == 10
    assert all(owner != 3 for _, owner in result.assignments)


def test_agents_agree_when_bid_messages_are_delayed_within_the_window() -> None:
    result = run(
        seed=91,
        order_count=12,
        bidding_window=2.0,
        max_message_delay=1.9,
    )

    assert len(result.assignments) == 12
    assert all(1 <= owner <= 5 for _, owner in result.assignments)


def test_seeded_message_loss_is_repeatable_and_merge_keeps_one_owner() -> None:
    first = run(seed=31415, order_count=16, message_loss_rate=0.35)
    second = run(seed=31415, order_count=16, message_loss_rate=0.35)

    assert first == second
    assert first.messages_dropped > 0
    assert len(first.assignments) == 16
    assert all(1 <= owner <= 5 for _, owner in first.assignments)


def test_split_claims_reconcile_through_delayed_agent_messages_without_loss() -> None:
    result = run(
        seed=881,
        order_count=4,
        bidding_window=2.0,
        max_message_delay=0.25,
        message_loss_rate=0.0,
        split_start=2.0,
        split_end=6.0,
    )

    assert result.messages_dropped == 0
    assert len(result.assignments) == 4
    assert result.claim_disagreements == 0


def test_split_claim_loss_can_leave_an_order_unassigned() -> None:
    result = run(
        seed=881,
        order_count=4,
        bidding_window=2.0,
        max_message_delay=0.25,
        message_loss_rate=0.2,
        split_start=2.0,
        split_end=6.0,
    )

    assert result.messages_dropped > 0
    assert len(result.assignments) == 3
    assert "order-001" not in dict(result.assignments)
