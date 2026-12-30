from swarm_core import Agent, Claim, DroneState, Heartbeat, MembershipTracker, Order


def test_failure_detected_after_five_simulated_seconds_and_unpicked_work_rebid() -> None:
    tracker = MembershipTracker((1, 2, 3), heartbeat_timeout=5.0)
    for drone_id in (1, 2, 3):
        tracker.heartbeat(drone_id, 0.0)
    assert tracker.update(4.99) == ()
    assert tracker.update(5.0) == (1, 2, 3)

    tracker = MembershipTracker((1, 2, 3), heartbeat_timeout=5.0)
    for drone_id in (1, 2, 3):
        tracker.heartbeat(drone_id, 0.0)
    tracker.failed.add(3)
    order = Order("seeded-1", (1.0, 0.0), (2.0, 0.0))
    states = {1: DroneState(1, (0.0, 0.0)), 2: DroneState(2, (8.0, 0.0)), 3: DroneState(3, (1.0, 0.0))}
    got = tracker.rebid((Claim("seeded-1", 3), Claim("picked", 3, picked_up=True)), {"seeded-1": order}, states)
    assert got == (Claim("seeded-1", 1, 2, False, 2.0),)


def test_one_lost_heartbeat_does_not_fail_drone_but_silence_does() -> None:
    tracker = MembershipTracker((1, 2), heartbeat_timeout=5.0)
    tracker.heartbeat(1, 0.0)
    tracker.heartbeat(2, 0.0)

    # Drone 2's heartbeat at t=1 is lost. A later heartbeat is received.
    tracker.heartbeat(1, 1.0)
    assert tracker.update(4.99) == ()
    tracker.heartbeat(2, 4.9)
    assert tracker.update(5.0) == ()
    assert tracker.update(9.89) == (1,)
    assert tracker.update(9.9) == (1, 2)


def test_agent_detects_failure_rebids_unpicked_and_marks_picked_parcel_lost() -> None:
    agent = Agent(1, fleet_ids=(1, 2))
    state = DroneState(1, (10.0, 0.0))
    unpicked = Order("unpicked", (0.0, 0.0), (2.0, 0.0), bidding_window=1.0)
    picked = Order("picked", (0.0, 0.0), (2.0, 0.0), bidding_window=1.0)
    agent.step(0.0, (unpicked, picked, Heartbeat(2, 0.0, (0.0, 0.0))), state)

    agent.step(
        1.0,
        (
            Claim("unpicked", 2, cost=2.0, sender_id=2),
            Claim("picked", 2, picked_up=True, cost=3.0, sender_id=2),
        ),
        state,
    )
    outgoing, _ = agent.step(5.0, (), state)

    assert agent.failure_detections[2] == 5.0
    assert agent.accepted_claims["unpicked"].owner == 1
    assert "unpicked" in agent.reassigned_order_ids
    assert agent.accepted_claims["picked"].owner == 2
    assert agent.accepted_claims["picked"].lost
    assert any(isinstance(message, Claim) and message.order_id == "unpicked" for message in outgoing)

