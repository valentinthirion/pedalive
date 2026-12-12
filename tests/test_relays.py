import pytest

from pedalive import store
from pedalive.relays import RelayManager


def test_enqueue_then_auto_assign_to_first_free_bike(manager, make_participant):
    a, b = make_participant("Alice"), make_participant("Bob")
    manager.enqueue(a); manager.enqueue(b)
    assert [q["name"] for q in manager.queue()] == ["Alice", "Bob"]
    manager.tick()
    relays = manager.open_relays()
    assert relays[1]["participant_id"] == a and relays[2]["participant_id"] == b
    assert relays[1]["started_at"] is None and relays[1]["name"] == "Alice"
    assert manager.queue() == []


def test_relay_starts_at_first_pedal_stroke(manager, make_participant, pico, clock):
    manager.enqueue(make_participant("Alice")); manager.tick()
    clock.advance(20); manager.tick()
    assert manager.open_relays()[1]["started_at"] is None
    pico.pedal(1); manager.tick()
    relay = manager.open_relays()[1]
    assert relay["started_at"] == clock.now and relay["distance_m"] == 6.0


def test_pedalling_on_free_bike_counts_nothing(manager, make_participant, pico):
    pico.pedal(1, revs=5); manager.tick()
    manager.enqueue(make_participant("Alice")); manager.tick()
    assert manager.open_relays()[1]["started_at"] is None


def test_enqueue_twice_rejected(manager, make_participant):
    a = make_participant("Alice"); manager.enqueue(a)
    with pytest.raises(ValueError, match="Déjà dans la file"):
        manager.enqueue(a)


def test_enqueue_rider_on_bike_rejected(manager, make_participant):
    a = make_participant("Alice"); manager.assign(a, 1)
    with pytest.raises(ValueError, match="Déjà sur un vélo"):
        manager.enqueue(a)


def test_dequeue(manager, make_participant):
    a = make_participant("Alice"); manager.enqueue(a)
    manager.dequeue(a)
    assert manager.queue() == []
    with pytest.raises(ValueError, match="Pas dans la file"):
        manager.dequeue(a)


def test_assign_busy_bike_rejected(manager, make_participant):
    manager.assign(make_participant("Alice"), 1)
    with pytest.raises(ValueError, match="Vélo occupé"):
        manager.assign(make_participant("Bob"), 1)


def test_assign_rider_twice_rejected(manager, make_participant):
    a = make_participant("Alice"); manager.assign(a, 1)
    with pytest.raises(ValueError, match="Déjà sur un vélo"):
        manager.assign(a, 2)


def test_assign_unknown_bike_rejected(manager, make_participant):
    with pytest.raises(ValueError, match="Vélo inconnu"):
        manager.assign(make_participant("Alice"), 5)


def test_manual_assign_removes_from_queue(manager, make_participant):
    a = make_participant("Alice"); manager.enqueue(a)
    manager.assign(a, 3)
    assert manager.queue() == [] and manager.open_relays()[3]["participant_id"] == a


def test_no_assignment_before_event_start(conn, bikes, clock):
    eid = store.create_event(conn, "E", "2027-03-20"); store.set_active_event(conn, eid)
    m = RelayManager(conn, bikes, clock)
    pid = store.create_participant(conn, eid, "Alice", store.list_categories(conn, eid)[2]["id"])
    m.enqueue(pid); m.tick()
    assert m.open_relays() == {}
    with pytest.raises(ValueError, match="pas en cours"):
        m.assign(pid, 1)


def test_no_assignment_after_event_end(manager, make_participant, clock):
    clock.advance(300 * 60)
    manager.enqueue(make_participant("Alice")); manager.tick()
    assert manager.open_relays() == {}


def test_tick_without_active_event_does_nothing(conn, bikes, clock):
    RelayManager(conn, bikes, clock).tick()
