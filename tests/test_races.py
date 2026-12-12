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


@pytest.fixture
def two_teams(conn, event, make_participant):
    from pedalive import store
    a, b = store.create_team(conn, event, "A"), store.create_team(conn, event, "B")
    members = {
        "A1": make_participant("A1", a), "A2": make_participant("A2", a),
        "B1": make_participant("B1", b),
    }
    return a, b, members


def test_team_race_members_take_turns(races, manager, pico, two_teams):
    a, b, m = two_teams
    races.prepare("team", 120.0, [{"bike_number": 1, "team_id": a}, {"bike_number": 2, "team_id": b}])
    assert manager.open_relays() == {}              # nobody assigned yet in a team race
    manager.assign(m["A1"], 1); manager.assign(m["B1"], 2)
    races.start()
    pico.pedal(1, revs=10); pico.pedal(2, revs=15); manager.tick(); races.tick()
    manager.stop(manager.open_relays()[1]["id"])
    manager.assign(m["A2"], 1)
    pico.pedal(1, revs=10); manager.tick(); races.tick()
    race = races.current()
    assert race["winner_bike"] == 1
    assert [(e["name"], e["distance_m"]) for e in race["entries"]] == [("A", 120.0), ("B", 90.0)]


def test_assign_non_member_in_team_race_rejected(races, manager, two_teams):
    a, b, m = two_teams
    races.prepare("team", 120.0, [{"bike_number": 1, "team_id": a}, {"bike_number": 2, "team_id": b}])
    with pytest.raises(ValueError, match="pas dans l'équipe de ce vélo"):
        manager.assign(m["B1"], 1)


def test_cancel_releases_bikes_to_queue(races, manager, make_participant):
    races.prepare("individual", *duel(make_participant))
    races.cancel()
    assert manager.open_relays() == {} and manager.reserved == {}
    assert races.current()["winner_bike"] is None
    waiting = make_participant("Hugo"); manager.enqueue(waiting); manager.tick()
    assert manager.open_relays()[1]["participant_id"] == waiting


def test_cancel_keeps_distance_already_ridden(races, manager, make_participant, pico, conn):
    races.prepare("individual", *duel(make_participant, 600.0)); races.start()
    pico.pedal(1, revs=5); manager.tick()
    races.cancel()
    assert conn.execute("SELECT SUM(distance_m) FROM relays").fetchone()[0] == 30.0


def test_cancel_without_race(races):
    with pytest.raises(ValueError, match="Aucune course"):
        races.cancel()


def test_same_participant_twice_rejected_without_side_effect(races, manager, make_participant, conn):
    a = make_participant("Alice")
    with pytest.raises(ValueError, match="Participant en double"):
        races.prepare("individual", 60, [{"bike_number": 1, "participant_id": a},
                                         {"bike_number": 2, "participant_id": a}])
    assert conn.execute("SELECT COUNT(*) FROM races").fetchone()[0] == 0
    assert manager.reserved == {} and manager.open_relays() == {}


def test_same_team_twice_rejected(races, two_teams):
    a, _, _ = two_teams
    with pytest.raises(ValueError, match="Équipe en double"):
        races.prepare("team", 60, [{"bike_number": 1, "team_id": a}, {"bike_number": 2, "team_id": a}])


def test_waiting_rider_on_race_bike_goes_back_to_queue_head(races, manager, make_participant):
    hugo, ines = make_participant("Hugo"), make_participant("Inès")
    manager.enqueue(hugo); manager.tick()            # Hugo assigned to bike 1, not started
    manager.enqueue(ines)
    races.prepare("individual", *duel(make_participant))
    assert [q["name"] for q in manager.queue()] == ["Hugo", "Inès"]
