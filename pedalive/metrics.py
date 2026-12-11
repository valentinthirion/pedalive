"""Per-bike metrics computed from the Pico's cumulative pulse counts."""

from collections import deque

from pedalive import NUM_BIKES
from pedalive.protocol import Sample


class Bike:
    """One bike: revolutions, distance, cadence and virtual speed.

    Feed it with ``add(t_ms, count)`` for every sample received.
    """

    def __init__(self, rollout_m: float = 6.0, window_s: float = 5.0, stop_s: float = 3.0):
        self.rollout_m = rollout_m
        self.window_s = window_s
        self.stop_s = stop_s
        self.revs = 0
        self._last_t_ms: int | None = None
        self._last_count = 0
        # (t_ms, revs) at each sample where the count went up.
        self._pulses: deque[tuple[int, int]] = deque()

    def add(self, t_ms: int, count: int) -> None:
        if self._last_t_ms is None:
            # A Pico already running sends non-zero counts: they do not count.
            self._last_t_ms, self._last_count = t_ms, count
            return
        if t_ms < self._last_t_ms:
            # Pico rebooted: uptime and counter restarted from 0.
            delta = count
            self._pulses.clear()  # old timestamps are no longer comparable
        elif count < self._last_count:
            # Time went on but the count dropped: corrupted line, not a reboot.
            return
        else:
            delta = count - self._last_count
        self.revs += delta
        self._last_t_ms, self._last_count = t_ms, count
        if delta > 0:
            self._pulses.append((t_ms, self.revs))
        self._drop_old_pulses()

    def _drop_old_pulses(self) -> None:
        oldest = self._last_t_ms - self.window_s * 1000
        while self._pulses and self._pulses[0][0] < oldest:
            self._pulses.popleft()

    def cadence_rpm(self) -> float:
        """Cadence from the time between pulses in the sliding window.

        With one pulse per revolution, counting pulses over 5 s would only
        give 12 rpm steps; timing them is much finer.
        """
        if len(self._pulses) < 2:
            return 0.0
        (t_first, revs_first), (t_last, revs_last) = self._pulses[0], self._pulses[-1]
        if t_last == t_first:  # duplicate timestamp
            return 0.0
        elapsed = self._last_t_ms - t_last
        if elapsed > self.stop_s * 1000:
            return 0.0
        cadence = 60_000 * (revs_last - revs_first) / (t_last - t_first)
        if elapsed > 0:
            # The next revolution is late: the rider is slowing down.
            cadence = min(cadence, 60_000 / elapsed)
        return cadence

    def speed_kmh(self) -> float:
        return self.cadence_rpm() * self.rollout_m * 60 / 1000

    def distance_m(self) -> float:
        return self.revs * self.rollout_m


class Bikes:
    """The 4 bikes, numbered 1 to 4 as on the bikes themselves."""

    def __init__(self, rollouts_m: list[float] | None = None):
        if rollouts_m is None:
            rollouts_m = [6.0] * NUM_BIKES
        if len(rollouts_m) != NUM_BIKES:
            raise ValueError(f"expected {NUM_BIKES} rollouts, got {len(rollouts_m)}")
        self._bikes = [Bike(rollout_m=r) for r in rollouts_m]

    def add(self, sample: Sample) -> None:
        for bike, count in zip(self._bikes, sample.counts):
            bike.add(sample.t_ms, count)

    def __getitem__(self, number: int) -> Bike:
        if not 1 <= number <= NUM_BIKES:
            raise IndexError(f"bike number must be 1 to {NUM_BIKES}, got {number}")
        return self._bikes[number - 1]

    def snapshot(self) -> list[dict]:
        """Current values of every bike, rounded to 1 decimal (for display and WebSocket)."""
        return [
            {
                "number": n,
                "revs": bike.revs,
                "cadence_rpm": round(bike.cadence_rpm(), 1),
                "speed_kmh": round(bike.speed_kmh(), 1),
                "distance_m": round(bike.distance_m(), 1),
            }
            for n, bike in enumerate(self._bikes, start=1)
        ]
