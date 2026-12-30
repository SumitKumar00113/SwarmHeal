from swarm_core import Claim, DroneState, MembershipTracker, Order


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
    assert got == (Claim("seeded-1", 1, 2, False),)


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

