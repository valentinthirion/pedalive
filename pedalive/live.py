"""Live state: sensor lines in, relays and races advanced, one state dict out."""

import threading
import time
from collections.abc import Callable, Iterable

from pedalive import rankings, store
from pedalive.metrics import Bikes
from pedalive.protocol import parse_line
from pedalive.races import RaceManager
from pedalive.relays import RelayManager

STALE_S = 3.0  # no sensor line for this long: show cadence and speed as 0


class Live:
    def __init__(self, conn, clock: Callable[[], float] = time.time,
                 monotonic: Callable[[], float] = time.monotonic):
        self.conn = conn
        self.clock = clock
        self.monotonic = monotonic
        self.bikes = Bikes([b["rollout_m"] for b in store.list_bikes(conn)])
        self.relays = RelayManager(conn, self.bikes, clock)
        self.races = RaceManager(conn, self.relays, clock)
        # The reader thread writes to bikes; the server loop reads them.
        self.lock = threading.RLock()
        self._last_line: float | None = None

    def feed(self, line: str) -> None:
        sample = parse_line(line)
        if sample is None:
            return
        with self.lock:
            self.bikes.add(sample)
            self._last_line = self.monotonic()

    def run_reader(self, lines: Iterable[str]) -> None:
        """Reader thread target: feed every line from the serial port or the simulator."""
        for line in lines:
            self.feed(line)

    def tick(self) -> None:
        with self.lock:
            self.relays.tick()
            self.races.tick()

    def set_rollout(self, number: int, rollout_m: float) -> None:
        store.update_bike(self.conn, number, rollout_m=rollout_m)
        with self.lock:
            self.bikes[number].rollout_m = rollout_m

    def state(self) -> dict:
        with self.lock:
            now = self.clock()
            stale = self._last_line is None or self.monotonic() - self._last_line > STALE_S
            try:
                event = store.active_event(self.conn)
            except ValueError:
                event = None
            open_relays = self.relays.open_relays() if event else {}
            return {
                "event": self._event_state(event, now) if event else None,
                "bikes": [self._bike_state(b, open_relays.get(b["number"]), stale, now)
                          for b in store.list_bikes(self.conn)],
                "queue": self.relays.queue() if event else [],
                "race": self.races.current() if event else None,
                "rankings": rankings.rankings(self.conn, event["id"]) if event else None,
            }

    def _event_state(self, event: dict, now: float) -> dict:
        if event["started_at"] is None:
            status = "not_started"
        elif store.is_running(event, now):
            status = "running"
        else:
            status = "finished"
        return {
            "id": event["id"], "name": event["name"], "date": event["date"],
            "goal_km": event["goal_km"], "donations_eur": event["donations_eur"],
            "remaining_s": store.remaining_s(event, now), "status": status,
            **rankings.totals(self.conn, event["id"]),
        }

    def _bike_state(self, bike: dict, relay: dict | None, stale: bool, now: float) -> dict:
        live_bike = self.bikes[bike["number"]]
        if relay is None:
            status = "free"
        elif relay["started_at"] is None:
            status = "assigned"
        else:
            status = "running"
        remaining = None
        if relay and relay["started_at"] is not None and relay["race_id"] is None:
            remaining = max(0.0, relay["planned_s"] - (now - relay["started_at"]))
        return {
            "number": bike["number"], "color": bike["color"], "status": status,
            "relay_id": relay["id"] if relay else None,
            "participant_id": relay["participant_id"] if relay else None,
            "name": relay["name"] if relay else None,
            "cadence_rpm": 0.0 if stale else round(live_bike.cadence_rpm(), 1),
            "speed_kmh": 0.0 if stale else round(live_bike.speed_kmh(), 1),
            "distance_m": round(relay["distance_m"], 1) if relay else 0.0,
            "remaining_s": remaining,
        }
