from swarm_core import Agent, Bid, DroneState, EnergyModel, Order


def test_energy_uses_payload_wind_and_seeded_noise() -> None:
    model = EnergyModel(noise_std_wh=0.0)
    route = ((0.0, 0.0), (1000.0, 0.0), (2000.0, 0.0), (3000.0, 0.0))

    light = model.route_energy_percent(*route, 0.0, 0.0, 0.0, noise_seed=4)
    loaded = model.route_energy_percent(*route, 5.0, 0.0, 0.0, noise_seed=4)
    tailwind = model.route_energy_percent(*route, 0.0, 8.0, 0.0, noise_seed=4)
    headwind = model.route_energy_percent(*route, 0.0, 8.0, 3.141592653589793, noise_seed=4)
    assert loaded > light
    assert headwind > tailwind

    noisy = EnergyModel(noise_std_wh=8.0)
    arguments = (*route, 1.0, 4.0, 1.0)
    assert noisy.route_energy_percent(*arguments, noise_seed=17) == noisy.route_energy_percent(
        *arguments, noise_seed=17
    )
    assert noisy.route_energy_percent(*arguments, noise_seed=17) != noisy.route_energy_percent(
        *arguments, noise_seed=18
    )


def test_agent_rejects_job_when_return_to_depot_breaks_reserve() -> None:
    agent = Agent(1, depot=(0.0, 0.0), safety_reserve_percent=10.0)
    state = DroneState(1, (0.0, 0.0), battery=60.0)
    order = Order("return-required", (1000.0, 0.0), (2000.0, 0.0), bidding_window=1.0)

    messages, goal = agent.step(0.0, (order,), state)

    assert goal is None
    assert not agent._bids[order.order_id]
    assert not any(isinstance(message, Bid) for message in messages)


def test_agent_bids_when_complete_route_fits_safety_reserve() -> None:
    agent = Agent(1, depot=(0.0, 0.0), safety_reserve_percent=20.0)
    state = DroneState(1, (0.0, 0.0), battery=100.0)
    order = Order("safe-route", (100.0, 0.0), (200.0, 0.0), payload_kg=1.0)

    messages, _ = agent.step(0.0, (order,), state)

    assert any(isinstance(message, Bid) and message.order_id == order.order_id for message in messages)
