"""Per-bike metrics computed from the Pico's cumulative pulse counts."""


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

    def add(self, t_ms: int, count: int) -> None:
        if self._last_t_ms is None:
            # A Pico already running sends non-zero counts: they do not count.
            self._last_t_ms, self._last_count = t_ms, count
            return
        if count < self._last_count or t_ms < self._last_t_ms:
            delta = count  # Pico rebooted: its counter restarted from 0.
        else:
            delta = count - self._last_count
        self.revs += delta
        self._last_t_ms, self._last_count = t_ms, count

    def distance_m(self) -> float:
        return self.revs * self.rollout_m
