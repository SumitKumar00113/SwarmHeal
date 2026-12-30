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


def test_agents_converge_after_one_misses_a_bid_and_stop_claiming() -> None:
    order = Order("missed-bid", (0.0, 0.0), (2.0, 0.0), created_at=0.0, bidding_window=1.0)
    agent1 = Agent(1, fleet_ids=(1, 2))
    agent2 = Agent(2, fleet_ids=(1, 2))
    state1 = DroneState(1, (0.0, 0.0))
    state2 = DroneState(2, (20.0, 0.0))

    bids1, _ = agent1.step(0.0, (order,), state1)
    bids2, _ = agent2.step(0.0, (order,), state2)
    bid1 = next(message for message in bids1 if isinstance(message, Bid))
    bid2 = next(message for message in bids2 if isinstance(message, Bid))

    claims1, _ = agent1.step(1.0, (bid1, bid2), state1)
    claims2, _ = agent2.step(1.0, (bid2,), state2)  # missed drone 1's bid
    claim1 = next(message for message in claims1 if isinstance(message, Claim))
    claim2 = next(message for message in claims2 if isinstance(message, Claim))
    assert claim1.owner == 1
    assert claim2.owner == 2

    settled1, _ = agent1.step(1.1, (claim2,), state1)
    settled2, _ = agent2.step(1.1, (claim1,), state2)
    assert agent1.accepted_claims[order.order_id].owner == 1
    assert agent2.accepted_claims[order.order_id].owner == 1
    relayed = [message for message in settled1 + settled2 if isinstance(message, Claim)]
    assert relayed and all(message.owner == 1 for message in relayed)

    final1, _ = agent1.step(1.2, tuple(message for message in settled2 if isinstance(message, Claim)), state1)
    final2, _ = agent2.step(1.2, tuple(message for message in settled1 if isinstance(message, Claim)), state2)
    assert not any(isinstance(message, Claim) for message in final1 + final2)
    later1, _ = agent1.step(1.3, (), state1)
    later2, _ = agent2.step(1.3, (), state2)
    assert not any(isinstance(message, Claim) for message in later1 + later2)


def test_bid_and_claim_received_before_order_are_kept_until_order_arrives() -> None:
    agent = Agent(1)
    state = DroneState(1, (10.0, 0.0))
    early_bid = Bid("early", 2, 30.0, 0.1)
    early_claim = Claim("early", 2, cost=1.0)

    before_order, _ = agent.step(0.0, (early_bid, early_claim), state)
    assert not any(isinstance(message, (Bid, Claim)) for message in before_order)

    order = Order("early", (0.0, 0.0), (2.0, 0.0), created_at=0.0, bidding_window=1.0)
    after_order, _ = agent.step(1.0, (order,), state)

    assert agent._bids["early"][2] == early_bid
    assert agent.accepted_claims["early"].owner == 2
    assert any(isinstance(message, Claim) and message.owner == 2 for message in after_order)
