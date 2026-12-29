from swarm_core import Agent, Bid, Claim, DroneState, Order, bid_cost, choose_winner


def test_bid_cost_is_distance_to_pickup_plus_delivery_leg() -> None:
    order = Order("o-1", (3.0, 4.0), (6.0, 8.0))
    state = DroneState(1, (0.0, 0.0))

    assert bid_cost(order, state) == 10.0


def test_winner_uses_lowest_cost_then_lowest_drone_id() -> None:
    bids = [
        Bid("o-1", 5, 7.0, 1.0),
        Bid("o-1", 3, 7.0, 2.0),
        Bid("o-1", 4, 6.99, 3.0),
    ]

    assert choose_winner(bids).drone_id == 4
    assert choose_winner(bids[:2]).drone_id == 3


def test_winner_is_independent_of_bid_arrival_order() -> None:
    bids = [Bid("o-1", drone_id, 5.0, float(drone_id)) for drone_id in (1, 2, 3, 4, 5)]

    assert choose_winner(bids).drone_id == choose_winner(reversed(bids)).drone_id == 1


def test_agent_closes_on_deadline_without_waiting_for_fleet_size() -> None:
    agent = Agent(1)
    state = DroneState(1, (0.0, 0.0))
    order = Order("o-1", (2.0, 0.0), (4.0, 0.0), created_at=10.0, bidding_window=2.0)

    opening_messages, opening_goal = agent.step(10.0, (order,), state)
    closing_messages, closing_goal = agent.step(12.0, (), state)

    assert opening_goal is None
    assert any(isinstance(message, Bid) for message in opening_messages)
    assert any(isinstance(message, Claim) and message.owner == 1 for message in closing_messages)
    assert closing_goal == order.pickup


def test_bid_received_after_window_does_not_change_closed_claim() -> None:
    agent = Agent(1)
    state = DroneState(1, (0.0, 0.0))
    order = Order("o-1", (2.0, 0.0), (4.0, 0.0), created_at=0.0, bidding_window=2.0)
    agent.step(0.0, (order,), state)

    messages, goal = agent.step(2.0, (), state)
    late_messages, late_goal = agent.step(2.1, (Bid("o-1", 2, 0.0, 1.0),), state)

    assert any(isinstance(message, Claim) and message.owner == 1 for message in messages)
    assert goal == order.pickup
    assert not any(isinstance(message, Claim) for message in late_messages)
    assert late_goal == order.pickup
