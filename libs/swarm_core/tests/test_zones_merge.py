from swarm_core import Claim, HomeZones, Order, merge_claims


def test_home_zone_and_waiting_limit() -> None:
    zones = HomeZones({1: (0.0, 0.0), 2: (10.0, 0.0)}, waiting_limit=4.0)
    order = Order("seeded-zone", (9.0, 0.0), (10.0, 0.0))
    assert zones.home(order.pickup) == 2
    assert not zones.accepts(1, order, 3.99, 0.0)
    assert zones.accepts(1, order, 4.0, 0.0)


def test_merge_keeps_picked_up_carrier_else_lowest_cost_then_id() -> None:
    picked = merge_claims((Claim("p", 4, picked_up=True), Claim("p", 1)), {("p", 4): 10.0, ("p", 1): 0.0})
    unpicked = merge_claims((Claim("u", 5), Claim("u", 2)), {("u", 5): 3.0, ("u", 2): 3.0})
    assert picked[0].owner == 4 and picked[0].picked_up
    assert unpicked[0].owner == 2

