import pytest
from conftest import FakeClock

from pedalive import store
from pedalive.live import Live
from pedalive.simulator import Simulator


@pytest.fixture
def mono():
    return FakeClock(now=0.0)


def test_state_without_event(conn, clock, mono):
    state = Live(conn, clock=clock, monotonic=mono).state()
    assert state["event"] is None and state["queue"] == [] and state["race"] is None
    assert [b["status"] for b in state["bikes"]] == ["free"] * 4
    assert state["bikes"][0]["color"] == "#E53935"


@pytest.fixture
def riding(conn, clock, mono, event, make_participant):
    """Alice on bike 1, 10 s at 60 rpm."""
    live = Live(conn, clock=clock, monotonic=mono)
    live.relays.enqueue(make_participant("Alice"))
    live.tick()
    sim = Simulator()
    sim.set_cadence(1, 60)
    for _ in range(100):
        live.feed(sim.step())
    live.feed("MicroPython v1.23")                  # garbage is ignored
    clock.advance(10)
    live.tick()
    return live


def test_feed_and_state(riding, clock):
    state = riding.state()
    bike = state["bikes"][0]
    assert bike["status"] == "running" and bike["name"] == "Alice"
    assert bike["cadence_rpm"] == pytest.approx(60, abs=3)
    assert bike["speed_kmh"] == pytest.approx(21.6, abs=1)
    assert bike["distance_m"] > 0
    assert 0 < bike["remaining_s"] <= 300
    assert state["event"]["status"] == "running" and state["event"]["distance_km"] > 0
    assert state["event"]["relay_count"] == 1
    assert state["rankings"]["speed"][0]["name"] == "Alice"
    assert [b["status"] for b in state["bikes"][1:]] == ["free"] * 3


def test_stale_stream_zeroes_speed(riding, mono):
    distance = riding.state()["bikes"][0]["distance_m"]
    mono.advance(3.1)
    bike = riding.state()["bikes"][0]
    assert bike["cadence_rpm"] == 0 and bike["speed_kmh"] == 0
    assert bike["distance_m"] == distance


def test_queue_in_state(conn, clock, mono, event, make_participant):
    live = Live(conn, clock=clock, monotonic=mono)
    for name in ("A", "B", "C", "D", "E"):
        live.relays.enqueue(make_participant(name))
    live.tick()
    state = live.state()
    assert [q["name"] for q in state["queue"]] == ["E"]
    assert [b["status"] for b in state["bikes"]] == ["assigned"] * 4


def test_set_rollout_updates_live_bike_and_db(conn, clock, mono):
    live = Live(conn, clock=clock, monotonic=mono)
    live.set_rollout(2, 5.0)
    assert live.bikes[2].rollout_m == 5.0
    assert store.list_bikes(conn)[1]["rollout_m"] == 5.0


def test_bikes_use_rollout_from_db(conn, clock, mono):
    store.update_bike(conn, 4, rollout_m=4.0)
    assert Live(conn, clock=clock, monotonic=mono).bikes[4].rollout_m == 4.0


def test_run_reader_feeds_lines(conn, clock, mono):
    live = Live(conn, clock=clock, monotonic=mono)
    live.run_reader(["0,0,0,0,0\n", "100,0,3,0,0\n"])
    assert live.bikes[2].revs == 3


def test_bike_state_has_participant_id(conn, clock, mono, event, make_participant):
    live = Live(conn, clock=clock, monotonic=mono)
    alice = make_participant("Alice")
    live.relays.enqueue(alice)
    live.tick()
    bikes = live.state()["bikes"]
    assert bikes[0]["participant_id"] == alice and bikes[1]["participant_id"] is None
