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


def test_relay_ends_after_planned_duration_and_next_takes_bike(manager, make_participant, pico, clock):
    riders = [make_participant(n) for n in ("Alice", "Bob", "Chloé", "David", "Emma")]
    for p in riders:
        manager.enqueue(p)
    manager.tick(); pico.pedal(1); manager.tick()   # bikes 1-4 taken, Emma waits
    clock.advance(299); manager.tick()
    assert manager.open_relays()[1]["participant_id"] == riders[0]
    clock.advance(1); manager.tick()
    assert manager.open_relays()[1]["participant_id"] == riders[4]


def test_extend_adds_60_seconds(manager, make_participant, pico, clock):
    manager.enqueue(make_participant("Alice")); manager.tick(); pico.pedal(1); manager.tick()
    rid = manager.open_relays()[1]["id"]
    manager.extend(rid)
    clock.advance(330); manager.tick()
    assert 1 in manager.open_relays()
    clock.advance(30); manager.tick()
    assert 1 not in manager.open_relays()


def test_stop_running_relay_keeps_distance(manager, make_participant, pico, conn):
    manager.enqueue(make_participant("Alice")); manager.tick()
    pico.pedal(1, revs=3); manager.tick()
    rid = manager.open_relays()[1]["id"]
    manager.stop(rid)
    row = conn.execute("SELECT ended_at, distance_m, revs FROM relays WHERE id = ?", (rid,)).fetchone()
    assert row["ended_at"] is not None and row["distance_m"] == 18.0 and row["revs"] == 3
    with pytest.raises(ValueError, match="Relais terminé"):
        manager.stop(rid)
    with pytest.raises(ValueError, match="Relais terminé"):
        manager.extend(rid)


def test_stop_counts_last_revolutions(manager, make_participant, pico, conn):
    manager.enqueue(make_participant("Alice")); manager.tick()
    pico.pedal(1, revs=3); manager.tick()
    pico.pedal(1, revs=2)                           # no tick before stop
    rid = manager.open_relays()[1]["id"]
    manager.stop(rid)
    assert conn.execute("SELECT revs FROM relays WHERE id = ?", (rid,)).fetchone()[0] == 5


def test_stop_assigned_relay_cancels_it(manager, make_participant, conn):
    manager.assign(make_participant("Alice"), 2)
    manager.stop(manager.open_relays()[2]["id"])
    assert conn.execute("SELECT COUNT(*) FROM relays").fetchone()[0] == 0


def test_stop_unknown_relay(manager):
    with pytest.raises(ValueError, match="Relais introuvable"):
        manager.stop(42)


def test_rollout_change_does_not_rewrite_past_distance(manager, make_participant, pico, bikes):
    manager.enqueue(make_participant("Alice")); manager.tick()
    pico.pedal(1, revs=10); manager.tick()          # 60 m
    bikes[1].rollout_m = 3.0
    pico.pedal(1, revs=10); manager.tick()          # + 30 m
    assert manager.open_relays()[1]["distance_m"] == 90.0


def test_server_restart_resumes_open_relays(conn, clock, make_participant, manager, pico):
    from conftest import FakePico
    from pedalive.metrics import Bikes
    manager.enqueue(make_participant("Alice")); manager.tick()
    pico.pedal(1, revs=10); manager.tick()          # 60 m
    new_bikes = Bikes(); new_pico = FakePico(new_bikes)   # new process: counters seen from 0
    restarted = RelayManager(conn, new_bikes, clock)
    new_pico.pedal(1, revs=5); restarted.tick()
    assert restarted.open_relays()[1]["distance_m"] == 90.0
