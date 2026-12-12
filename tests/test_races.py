import pytest

from pedalive.races import RaceManager


@pytest.fixture
def races(conn, manager, clock):
    return RaceManager(conn, manager, clock)


def duel(make_participant, target_m=60.0):
    a, b = make_participant("Alice"), make_participant("Bob")
    return target_m, [{"bike_number": 1, "participant_id": a}, {"bike_number": 2, "participant_id": b}]


def test_prepare_stops_relays_and_reserves_bikes(races, manager, make_participant, pico, conn):
    zoe = make_participant("Zoé")
    manager.assign(zoe, 1); pico.pedal(1); manager.tick()
    target, entries = duel(make_participant)
    rid = races.prepare("individual", target, entries)
    assert conn.execute("SELECT ended_at FROM relays WHERE participant_id = ?", (zoe,)).fetchone()[0] is not None
    assert manager.reserved == {1: rid, 2: rid}
    open_ = manager.open_relays()
    assert open_[1]["participant_id"] == entries[0]["participant_id"] and open_[1]["race_id"] == rid
    waiting = make_participant("Hugo"); manager.enqueue(waiting); manager.tick()
    assert manager.open_relays()[3]["participant_id"] == waiting


def test_pedalling_before_start_does_not_count(races, manager, make_participant, pico):
    races.prepare("individual", *duel(make_participant))
    pico.pedal(1, revs=5); manager.tick(); races.tick()
    relay = manager.open_relays()[1]
    assert relay["started_at"] is None and relay["distance_m"] == 0
    races.start()
    assert manager.open_relays()[1]["started_at"] is not None
    pico.pedal(1); manager.tick()
    assert manager.open_relays()[1]["distance_m"] == 6.0


def test_first_to_target_wins(races, manager, make_participant, pico):
    races.prepare("individual", *duel(make_participant, 60.0)); races.start()
    pico.pedal(1, revs=10); pico.pedal(2, revs=8); manager.tick(); races.tick()
    race = races.current()
    assert race["winner_bike"] == 1 and race["ended_at"] is not None
    assert [e["distance_m"] for e in race["entries"]] == [60.0, 48.0]
    assert [e["name"] for e in race["entries"]] == ["Alice", "Bob"]
    assert manager.open_relays() == {} and manager.reserved == {}


def test_race_relays_have_no_time_limit(races, manager, make_participant, pico, clock):
    races.prepare("individual", *duel(make_participant, 600.0)); races.start()
    pico.pedal(1); clock.advance(400); manager.tick(); races.tick()
    assert 1 in manager.open_relays()


@pytest.mark.parametrize("revs1, revs2, winner", [(11, 12, 2), (12, 12, 1)])
def test_tie_goes_to_larger_distance_then_lower_bike(races, manager, make_participant, pico, revs1, revs2, winner):
    races.prepare("individual", *duel(make_participant, 60.0)); races.start()
    pico.pedal(1, revs=revs1); pico.pedal(2, revs=revs2); manager.tick(); races.tick()
    assert races.current()["winner_bike"] == winner


def test_second_race_rejected(races, make_participant):
    races.prepare("individual", *duel(make_participant))
    c, d = make_participant("Chloé"), make_participant("David")
    with pytest.raises(ValueError, match="déjà en cours"):
        races.prepare("individual", 60, [{"bike_number": 3, "participant_id": c},
                                         {"bike_number": 4, "participant_id": d}])


def test_prepare_validates_entries(races, make_participant, manager):
    a = make_participant("Alice")
    with pytest.raises(ValueError, match="2 à 4"):
        races.prepare("individual", 60, [{"bike_number": 1, "participant_id": a}])
    with pytest.raises(ValueError, match="Vélos en double"):
        races.prepare("individual", 60, [{"bike_number": 1, "participant_id": a},
                                         {"bike_number": 1, "participant_id": make_participant("Bob")}])
    with pytest.raises(ValueError, match="Distance cible"):
        races.prepare("individual", 0, duel(make_participant)[1])
    assert manager.reserved == {}


def test_start_without_race(races):
    with pytest.raises(ValueError, match="Aucune course préparée"):
        races.start()


def test_server_restart_keeps_bikes_reserved(conn, races, manager, make_participant, clock):
    from pedalive.relays import RelayManager
    rid = races.prepare("individual", *duel(make_participant))
    new_manager = RelayManager(conn, manager.bikes, clock)
    RaceManager(conn, new_manager, clock)
    assert new_manager.reserved == {1: rid, 2: rid}


def test_current_none_without_race(races):
    assert races.current() is None
