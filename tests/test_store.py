import pytest

from pedalive import store


def test_create_event_with_default_categories(conn):
    eid = store.create_event(conn, "PédaLive 2027", "2027-03-20")
    ev = store.get_event(conn, eid)
    assert ev["duration_min"] == 300 and ev["relay_duration_s"] == 300 and ev["donations_eur"] == 0
    cats = store.list_categories(conn, eid)
    assert [(c["name"], c["min_age"], c["max_age"]) for c in cats] == [
        ("Enfants", None, 11), ("Ados", 12, 17), ("Adultes", 18, None)]


def test_get_unknown_event(conn):
    with pytest.raises(ValueError, match="Événement introuvable"):
        store.get_event(conn, 42)


def test_list_events(conn):
    store.create_event(conn, "A", "2027-03-20")
    store.create_event(conn, "B", "2028-03-18")
    assert [e["name"] for e in store.list_events(conn)] == ["A", "B"]


def test_update_event_donations(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    store.update_event(conn, eid, donations_eur=1234.56)
    assert store.get_event(conn, eid)["donations_eur"] == 1234.56


def test_update_event_rejects_unknown_field(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    with pytest.raises(ValueError):
        store.update_event(conn, eid, started_at=0)


def test_active_event(conn):
    with pytest.raises(ValueError, match="Aucun événement actif"):
        store.active_event(conn)
    eid = store.create_event(conn, "E", "2027-03-20")
    store.set_active_event(conn, eid)
    assert store.active_event(conn)["id"] == eid


def test_cannot_change_active_event_with_open_relay(conn):
    e1 = store.create_event(conn, "E1", "2027-03-20")
    e2 = store.create_event(conn, "E2", "2027-03-21")
    store.set_active_event(conn, e1)
    cat = store.list_categories(conn, e1)[0]["id"]
    pid = conn.execute("INSERT INTO participants (event_id, name, category_id) VALUES (?, 'A', ?)",
                       (e1, cat)).lastrowid
    conn.execute("INSERT INTO relays (event_id, participant_id, bike_number, assigned_at, planned_s)"
                 " VALUES (?, ?, 1, 0, 300)", (e1, pid))
    with pytest.raises(ValueError, match="Des relais sont en cours"):
        store.set_active_event(conn, e2)


def test_start_and_remaining(conn):
    eid = store.create_event(conn, "E", "2027-03-20", duration_min=300)
    ev = store.get_event(conn, eid)
    assert store.remaining_s(ev, 0) == 18_000 and not store.is_running(ev, 0)
    store.start_event(conn, eid, now=1000.0)
    ev = store.get_event(conn, eid)
    assert store.remaining_s(ev, 1060.0) == 17_940 and store.is_running(ev, 1060.0)
    assert store.remaining_s(ev, 1000.0 + 18_000 + 5) == 0 and not store.is_running(ev, 19_005.0)
    with pytest.raises(ValueError, match="déjà démarré"):
        store.start_event(conn, eid, now=2000.0)


def test_event_duration_is_a_parameter(conn):
    eid = store.create_event(conn, "E", "2027-03-20", duration_min=180)
    store.start_event(conn, eid, now=0.0)
    ev = store.get_event(conn, eid)
    assert store.is_running(ev, 10_799.0) and not store.is_running(ev, 10_800.0)


def test_update_category_age_range(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    cid = store.list_categories(conn, eid)[0]["id"]
    store.update_category(conn, cid, max_age=10)
    assert store.list_categories(conn, eid)[0]["max_age"] == 10


def test_create_category(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    store.create_category(conn, eid, "Seniors", min_age=65)
    assert store.list_categories(conn, eid)[-1]["name"] == "Seniors"


@pytest.fixture
def eid(conn):
    return store.create_event(conn, "E", "2027-03-20")


def adults(conn, eid):
    return store.list_categories(conn, eid)[2]["id"]


def test_create_participant_with_team(conn, eid):
    tid = store.create_team(conn, eid, "Rouge")
    pid = store.create_participant(conn, eid, "  Alice ", adults(conn, eid), tid)
    assert store.list_teams(conn, eid) == [{"id": tid, "event_id": eid, "name": "Rouge"}]
    p = store.list_participants(conn, eid)[0]
    assert (p["id"], p["name"], p["category_name"], p["team_name"]) == (pid, "Alice", "Adultes", "Rouge")
    assert store.get_participant(conn, pid)["name"] == "Alice"


def test_participant_without_team(conn, eid):
    store.create_participant(conn, eid, "Bob", adults(conn, eid))
    assert store.list_participants(conn, eid)[0]["team_name"] is None


def test_participant_name_required(conn, eid):
    with pytest.raises(ValueError, match="Nom obligatoire"):
        store.create_participant(conn, eid, "  ", adults(conn, eid))


def test_participant_category_from_other_event_rejected(conn, eid):
    other = store.create_event(conn, "Autre", "2028-03-18")
    with pytest.raises(ValueError, match="Catégorie inconnue pour cet événement"):
        store.create_participant(conn, eid, "Alice", adults(conn, other))


def test_participant_team_from_other_event_rejected(conn, eid):
    other = store.create_event(conn, "Autre", "2028-03-18")
    tid = store.create_team(conn, other, "Bleu")
    with pytest.raises(ValueError, match="Équipe inconnue pour cet événement"):
        store.create_participant(conn, eid, "Alice", adults(conn, eid), tid)


def test_get_unknown_participant(conn):
    with pytest.raises(ValueError, match="Participant introuvable"):
        store.get_participant(conn, 42)


def test_update_bike_rollout(conn):
    store.update_bike(conn, 3, rollout_m=4.5, color="#123456")
    bike = store.list_bikes(conn)[2]
    assert (bike["number"], bike["rollout_m"], bike["color"]) == (3, 4.5, "#123456")


def test_update_bike_rejects_zero_rollout(conn):
    with pytest.raises(ValueError, match="Développement invalide"):
        store.update_bike(conn, 1, rollout_m=0)


def test_update_unknown_bike(conn):
    with pytest.raises(ValueError, match="Vélo inconnu"):
        store.update_bike(conn, 5, color="#000000")
