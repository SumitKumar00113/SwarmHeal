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
