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
    assert client.patch("/api/bikes/2", json={"rollout_m": 0}).status_code == 422


def test_manual_assign_extend_and_stop_relay(client, running_event):
    pid = register(client, "Alice", enqueue=False)
    rid = client.post("/api/relays", json={"participant_id": pid, "bike_number": 3}).json()["id"]
    assert client.post(f"/api/relays/{rid}/extend", json={}).status_code == 200
    assert client.post(f"/api/relays/{rid}/stop").status_code == 200
    assert client.post(f"/api/relays/{rid}/stop").json()["detail"] == "Relais introuvable"


def duel_body(client):
    a, b = register(client, "Alice", enqueue=False), register(client, "Bob", enqueue=False)
    return {"kind": "individual", "target_m": 500,
            "entries": [{"bike_number": 1, "participant_id": a}, {"bike_number": 2, "participant_id": b}]}


def test_race_flow_via_api(client, running_event):
    r = client.post("/api/races", json=duel_body(client))
    assert r.status_code == 200, r.text
    assert client.post("/api/races/start").status_code == 200
    assert client.get("/api/state").json()["race"]["started_at"] is not None
    assert client.post("/api/races/cancel").status_code == 200
    races = client.get("/api/races").json()
    assert len(races) == 1 and races[0]["ended_at"] is not None and races[0]["winner_bike"] is None


def test_second_race_is_400(client, running_event):
    client.post("/api/races", json=duel_body(client))
    r = client.post("/api/races", json=duel_body(client))
    assert r.status_code == 400 and r.json()["detail"] == "Une course est déjà en cours"


def test_unknown_race_kind_is_400(client, running_event):
    body = duel_body(client) | {"kind": "relais"}
    assert client.post("/api/races", json=body).status_code == 400


def test_websocket_sends_state(live):
    with TestClient(create_app(live, tick_s=0.05)) as client:
        with client.websocket_connect("/ws") as ws:
            first, second = ws.receive_json(), ws.receive_json()
    assert len(first["bikes"]) == 4 and "queue" in second


def test_background_loop_assigns_bikes(live):
    import time
    with TestClient(create_app(live, tick_s=0.05)) as client:
        eid = client.post("/api/events", json={"name": "E", "date": "2027-03-20"}).json()["id"]
        client.post(f"/api/events/{eid}/activate"); client.post(f"/api/events/{eid}/start")
        register(client, "Alice")
        time.sleep(0.3)
        assert client.get("/api/state").json()["bikes"][0]["name"] == "Alice"


def test_relay_routes_wait_for_the_sensor_lock(client, live, running_event):
    """Routes that read the bikes must not run while the reader thread updates them."""
    import threading
    pid = register(client, "Alice", enqueue=False)
    result = {}

    def call():
        result["r"] = client.post("/api/relays", json={"participant_id": pid, "bike_number": 1})

    with live.lock:
        thread = threading.Thread(target=call)
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
    thread.join(5)
    assert result["r"].status_code == 200


def test_null_on_required_field_is_400(client, running_event):
    r = client.patch(f"/api/events/{running_event}", json={"name": None})
    assert r.status_code == 400 and r.json()["detail"] == "Champ obligatoire : name"


def test_null_category_name_is_400(client, running_event):
    r = client.patch(f"/api/categories/{adults(client)}", json={"name": None})
    assert r.status_code == 400


def test_goal_can_be_cleared(client, running_event):
    client.patch(f"/api/events/{running_event}", json={"goal_km": 100})
    assert client.patch(f"/api/events/{running_event}", json={"goal_km": None}).status_code == 200
    assert client.get("/api/events").json()[0]["goal_km"] is None


def test_negative_values_rejected(client, running_event):
    pid = register(client, "Alice", enqueue=False)
    rid = client.post("/api/relays", json={"participant_id": pid, "bike_number": 1}).json()["id"]
    assert client.post(f"/api/relays/{rid}/extend", json={"seconds": -60}).status_code == 422
    assert client.post("/api/events", json={"name": "E", "date": "2027-03-20", "duration_min": 0}).status_code == 422
    assert client.patch(f"/api/events/{running_event}", json={"relay_duration_s": 0}).status_code == 422
    assert client.patch("/api/bikes/1", json={"rollout_m": -1}).status_code == 422


def test_regie_page_served(client):
    r = client.get("/regie")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "PédaLive - Régie" in r.text


def test_root_redirects_to_regie(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/regie"


def test_static_js_served(client):
    r = client.get("/static/js/format.js")
    assert r.status_code == 200 and "export function formatClock" in r.text


def test_ecran_page_served(client):
    r = client.get("/ecran")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "PédaLive - Grand écran" in r.text and '<canvas id="track"' in r.text
