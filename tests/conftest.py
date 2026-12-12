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
