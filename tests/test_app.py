import pytest
from fastapi.testclient import TestClient

from pedalive.app import create_app
from pedalive.db import connect
from pedalive.live import Live


@pytest.fixture
def live(clock):
    return Live(connect(":memory:"), clock=clock)


@pytest.fixture
def client(live):
    return TestClient(create_app(live))


@pytest.fixture
def running_event(client):
    eid = client.post("/api/events", json={"name": "PédaLive", "date": "2027-03-20"}).json()["id"]
    assert client.post(f"/api/events/{eid}/activate").status_code == 200
    assert client.post(f"/api/events/{eid}/start").status_code == 200
    return eid


def adults(client):
    return client.get("/api/categories").json()[2]["id"]


def register(client, name, enqueue=True):
    r = client.post("/api/participants", json={"name": name, "category_id": adults(client), "enqueue": enqueue})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_full_registration_flow(client, live, running_event):
    register(client, "Alice")
    assert [q["name"] for q in client.get("/api/queue").json()] == ["Alice"]
    live.tick()
    bike = client.get("/api/state").json()["bikes"][0]
    assert bike["name"] == "Alice" and bike["status"] == "assigned"


def test_events_list_and_custom_duration(client):
    client.post("/api/events", json={"name": "Court", "date": "2027-03-20", "duration_min": 180, "goal_km": 250})
    ev = client.get("/api/events").json()[0]
    assert (ev["duration_min"], ev["goal_km"]) == (180, 250)


def test_invalid_date_is_422(client):
    assert client.post("/api/events", json={"name": "E", "date": "20/03/2027"}).status_code == 422


def test_error_is_400_in_french(client):
    r = client.post("/api/participants", json={"name": "Alice", "category_id": 1})
    assert r.status_code == 400 and r.json() == {"detail": "Aucun événement actif"}


def test_donations_update(client, running_event):
    r = client.patch(f"/api/events/{running_event}", json={"donations_eur": 250.5})
    assert r.status_code == 200
    assert client.get("/api/state").json()["event"]["donations_eur"] == 250.5


def test_double_enqueue_is_400(client, running_event):
    pid = register(client, "Alice")
    r = client.post("/api/queue", json={"participant_id": pid})
    assert r.status_code == 400 and r.json()["detail"] == "Déjà dans la file"


def test_dequeue(client, running_event):
    pid = register(client, "Alice")
    assert client.delete(f"/api/queue/{pid}").status_code == 200
    assert client.get("/api/queue").json() == []


def test_categories_and_teams(client, running_event):
    client.patch(f"/api/categories/{adults(client)}", json={"min_age": 16})
    assert client.get("/api/categories").json()[2]["min_age"] == 16
    client.post("/api/categories", json={"name": "Seniors", "min_age": 65})
    assert client.get("/api/categories").json()[3]["name"] == "Seniors"
    tid = client.post("/api/teams", json={"name": "Rouge"}).json()["id"]
    client.post("/api/participants", json={"name": "Bob", "category_id": adults(client), "team_id": tid})
    assert client.get("/api/participants").json()[0]["team_name"] == "Rouge"


def test_patch_bike(client, live):
    assert client.patch("/api/bikes/2", json={"rollout_m": 5, "color": "#000000"}).status_code == 200
    assert live.bikes[2].rollout_m == 5
    assert client.get("/api/bikes").json()[1]["color"] == "#000000"
    assert client.patch("/api/bikes/2", json={"rollout_m": 0}).status_code == 400


def test_manual_assign_extend_and_stop_relay(client, running_event):
    pid = register(client, "Alice", enqueue=False)
    rid = client.post("/api/relays", json={"participant_id": pid, "bike_number": 3}).json()["id"]
    assert client.post(f"/api/relays/{rid}/extend", json={}).status_code == 200
    assert client.post(f"/api/relays/{rid}/stop").status_code == 200
    assert client.post(f"/api/relays/{rid}/stop").json()["detail"] == "Relais introuvable"
