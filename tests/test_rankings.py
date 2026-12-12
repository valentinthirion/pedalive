import pytest

from pedalive import store
from pedalive.rankings import rankings, totals


@pytest.fixture
def data(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    cats = {c["name"]: c["id"] for c in store.list_categories(conn, eid)}
    red = store.create_team(conn, eid, "Rouge")
    store.create_team(conn, eid, "Bleu")             # no relay yet
    alice = store.create_participant(conn, eid, "Alice", cats["Adultes"], red)
    bob = store.create_participant(conn, eid, "Bob", cats["Enfants"], red)
    chloe = store.create_participant(conn, eid, "Chloé", cats["Adultes"])

    def relay(pid, distance, speed, started=True):
        conn.execute(
            "INSERT INTO relays (event_id, participant_id, bike_number, assigned_at, started_at,"
            " planned_s, distance_m, max_speed_kmh) VALUES (?, ?, 1, 0, ?, 300, ?, ?)",
            (eid, pid, 1 if started else None, distance, speed))
    relay(alice, 1000, 28); relay(alice, 500, 30); relay(bob, 800, 25); relay(chloe, 1200, 32)
    relay(bob, 0, 0, started=False)
    conn.commit()
    return eid


def test_totals(conn, data):
    assert totals(conn, data) == {"distance_km": 3.5, "relay_count": 4}


def test_totals_empty_event(conn):
    eid = store.create_event(conn, "Vide", "2027-03-20")
    assert totals(conn, eid) == {"distance_km": 0.0, "relay_count": 0}


def test_rankings_by_category(conn, data):
    cats = {c["category"]: c["rows"] for c in rankings(conn, data)["categories"]}
    assert cats["Adultes"] == [{"name": "Alice", "distance_m": 1500}, {"name": "Chloé", "distance_m": 1200}]
    assert cats["Enfants"] == [{"name": "Bob", "distance_m": 800}]
    assert cats["Ados"] == []


def test_rankings_by_team(conn, data):
    assert rankings(conn, data)["teams"] == [{"name": "Rouge", "distance_m": 2300},
                                             {"name": "Bleu", "distance_m": 0}]


def test_speed_record(conn, data):
    assert rankings(conn, data)["speed"] == [{"name": "Chloé", "max_speed_kmh": 32},
                                             {"name": "Alice", "max_speed_kmh": 30},
                                             {"name": "Bob", "max_speed_kmh": 25}]


def test_limit(conn, data):
    assert len(rankings(conn, data, limit=1)["speed"]) == 1
