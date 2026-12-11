"""Bike simulator producing the same serial lines as the Pico, to work without hardware."""

import random
import time
from collections.abc import Iterator

from pedalive import NUM_BIKES
from pedalive.protocol import Sample, format_line


class Simulator:
    """Simulated Pico: every bike starts at 0 rpm, uptime starts at 0 ms."""

    def __init__(self, period_ms: int = 100):
        self.period_ms = period_ms
        self.reboot()
        self._rpm = [0.0] * NUM_BIKES

    def set_cadence(self, number: int, rpm: float) -> None:
        self._rpm[number - 1] = rpm

    def reboot(self) -> None:
        """Reset uptime and counters, like a Pico being unplugged and plugged back in."""
        self.t_ms = 0
        # Phase in rpm x ms: count = phase // 60000. Accumulating rpm * period / 60000
        # as a float would drift (0.1 added 100 times is 9.999...).
        self._phase = [0.0] * NUM_BIKES

    def step(self) -> str:
        """Advance by one period and return the line the Pico would send."""
        self.t_ms += self.period_ms
        for i, rpm in enumerate(self._rpm):
            self._phase[i] += rpm * self.period_ms
        counts = tuple(int(p // 60_000) for p in self._phase)
        return format_line(Sample(self.t_ms, counts))


def simulated_lines(sim: Simulator, rng: random.Random | None = None) -> Iterator[str]:
    """Endless real-time demo: every 10 s each bike gets a new random cadence,
    about one bike in three stopped (to show relay changes)."""
    rng = rng or random.Random()
    steps_per_change = 10_000 // sim.period_ms
    step = 0
    while True:
        if step % steps_per_change == 0:
            for number in range(1, NUM_BIKES + 1):
                rpm = 0 if rng.random() < 1 / 3 else rng.randint(45, 95)
                sim.set_cadence(number, rpm)
        yield sim.step()
        step += 1
        time.sleep(sim.period_ms / 1000)
