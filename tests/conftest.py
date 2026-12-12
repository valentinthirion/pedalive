import pytest

from pedalive.db import connect


class FakeClock:
    """Injectable wall clock (epoch seconds)."""

    def __init__(self, now: float = 1_000_000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def conn():
    return connect(":memory:")


@pytest.fixture
def clock():
    return FakeClock()


class FakePico:
    """Feeds a Bikes object like the real Pico would: cumulative counts, t_ms + 100 per line."""

    def __init__(self, bikes):
        self.bikes = bikes
        self.counts = [0, 0, 0, 0]
        self.t_ms = 0
        self._send()  # first sample = reference

    def _send(self):
        from pedalive.protocol import Sample
        self.bikes.add(Sample(self.t_ms, tuple(self.counts)))

    def pedal(self, number: int, revs: int = 1) -> None:
        self.counts[number - 1] += revs
        self.t_ms += 100
        self._send()


@pytest.fixture
def event(conn, clock):
    """An active event, started now."""
    from pedalive import store
    eid = store.create_event(conn, "PédaLive", "2027-03-20")
    store.set_active_event(conn, eid)
    store.start_event(conn, eid, now=clock.now)
    return eid


@pytest.fixture
def bikes():
    from pedalive.metrics import Bikes
    return Bikes()


@pytest.fixture
def pico(bikes):
    return FakePico(bikes)


@pytest.fixture
def manager(conn, bikes, clock, event):
    from pedalive.relays import RelayManager
    return RelayManager(conn, bikes, clock)


@pytest.fixture
def make_participant(conn, event):
    from pedalive import store
    adults = store.list_categories(conn, event)[2]["id"]

    def make(name: str, team_id: int | None = None) -> int:
        return store.create_participant(conn, event, name, adults, team_id)
    return make
