from swarm_core import Agent, Claim, DroneState, HomeZones, Order, merge_claims


def test_home_zone_and_waiting_limit() -> None:
    zones = HomeZones({1: (0.0, 0.0), 2: (10.0, 0.0)}, waiting_limit=4.0)
    order = Order("seeded-zone", (9.0, 0.0), (10.0, 0.0))
    assert zones.home(order.pickup) == 2
    assert not zones.accepts(order, 3.99, 0.0, {1})
    assert zones.accepts(order, 4.0, 0.0, {1})
    assert zones.accepts(order, 0.0, 0.0, {1, 2})


def test_default_waiting_limit_is_twenty_seconds() -> None:
    zones = HomeZones({1: (0.0, 0.0)})
    agent = Agent(1, home_zones={1: (0.0, 0.0)})
    assert zones.waiting_limit == 20.0
    assert agent.zones is not None and agent.zones.waiting_limit == 20.0


def test_merge_keeps_picked_up_carrier_else_lowest_cost_then_id() -> None:
    picked = merge_claims((Claim("p", 4, picked_up=True), Claim("p", 1)), {("p", 4): 10.0, ("p", 1): 0.0})
    unpicked = merge_claims((Claim("u", 5), Claim("u", 2)), {("u", 5): 3.0, ("u", 2): 3.0})
    assert picked[0].owner == 4 and picked[0].picked_up
    assert unpicked[0].owner == 2


def test_agents_keep_picked_carrier_when_split_claims_reconnect() -> None:
    order = Order("split-picked", (0.0, 0.0), (4.0, 0.0), bidding_window=1.0)
    agent1 = Agent(1, fleet_ids=(1, 2))
    agent2 = Agent(2, fleet_ids=(1, 2))
    state1 = DroneState(1, (0.0, 0.0))
    state2 = DroneState(2, (8.0, 0.0))

    left, _ = agent1.step(1.0, (order, Claim("split-picked", 1, 2, True, 20.0, 1)), state1)
    right, _ = agent2.step(1.0, (order, Claim("split-picked", 2, 1, False, 0.0, 2)), state2)
    left_claims = tuple(message for message in left if isinstance(message, Claim))
    right_claims = tuple(message for message in right if isinstance(message, Claim))
    agent1.step(1.1, right_claims, state1)
    agent2.step(1.1, left_claims, state2)

    assert agent1.accepted_claims[order.order_id].owner == 1
    assert agent2.accepted_claims[order.order_id].owner == 1
    assert agent2.accepted_claims[order.order_id].picked_up

