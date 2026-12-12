"""Queue and relay lifecycle: assignment, start at first pedal stroke, end."""

import time
from collections.abc import Callable

from pedalive import NUM_BIKES, store
from pedalive.metrics import Bikes


class RelayManager:
    """Single queue, automatic assignment to free bikes, relay timing and distance.

    A relay is "assigned" (started_at empty), "running" (started_at set) or
    "finished" (ended_at set). A bike is free when it has no unfinished relay.
    """

    def __init__(self, conn, bikes: Bikes, clock: Callable[[], float] = time.time):
        self.conn = conn
        self.bikes = bikes
        self.clock = clock
        # Bikes reserved by a race: bike number -> race id.
        self.reserved: dict[int, int] = {}
        # Bike revolutions already counted for each unfinished relay.
        # After a server restart, a new Bikes object only counts revolutions
        # from now on: open relays resume from their stored distance.
        self._last_revs: dict[int, int] = {
            r["id"]: bikes[r["bike_number"]].revs for r in self.open_relays().values()
        }
        # Assigned relays allowed to start: the bike has been seen idle since the
        # assignment, so the previous rider's last strokes do not start it.
        self._armed: set[int] = set()
        # Bikes whose relay just ended: the rider may still be on them.
        self._just_freed: set[int] = set()

    # --- Queue ------------------------------------------------------------

    def enqueue(self, participant_id: int) -> None:
        event = store.active_event(self.conn)
        self._check_participant(participant_id, event)
        if self._in_queue(participant_id):
            raise ValueError("Déjà dans la file")
        if self._riding(participant_id):
            raise ValueError("Déjà sur un vélo")
        self.conn.execute("INSERT INTO queue (event_id, participant_id) VALUES (?, ?)",
                          (event["id"], participant_id))
        self.conn.commit()

    def enqueue_first(self, participant_id: int) -> None:
        """Put a participant back at the head of the queue (they lost their bike to a race)."""
        event = store.active_event(self.conn)
        self.conn.execute(
            "INSERT INTO queue (id, event_id, participant_id)"
            " VALUES ((SELECT COALESCE(MIN(id), 1) - 1 FROM queue), ?, ?)",
            (event["id"], participant_id))
        self.conn.commit()

    def dequeue(self, participant_id: int) -> None:
        if not self._in_queue(participant_id):
            raise ValueError("Pas dans la file")
        self.conn.execute("DELETE FROM queue WHERE participant_id = ?", (participant_id,))
        self.conn.commit()

    def queue(self) -> list[dict]:
        event = store.active_event(self.conn)
        rows = self.conn.execute(
            "SELECT q.participant_id, p.name FROM queue q JOIN participants p ON p.id = q.participant_id"
            " WHERE q.event_id = ? ORDER BY q.id", (event["id"],))
        return [dict(r) for r in rows]

    # --- Relays -----------------------------------------------------------

    def assign(self, participant_id: int, bike_number: int) -> int:
        event = store.active_event(self.conn)
        if not store.is_running(event, self.clock()):
            raise ValueError("L'événement n'est pas en cours")
        if not 1 <= bike_number <= NUM_BIKES:
            raise ValueError("Vélo inconnu")
        self._check_participant(participant_id, event)
        if bike_number in self.open_relays():
            raise ValueError("Vélo occupé")
        if self._riding(participant_id):
            raise ValueError("Déjà sur un vélo")
        race_id = self.reserved.get(bike_number)
        if race_id is not None:
            self._check_team_member(race_id, bike_number, participant_id)
        planned_s = 0 if race_id is not None else event["relay_duration_s"]
        relay_id = self.conn.execute(
            "INSERT INTO relays (event_id, participant_id, bike_number, assigned_at, planned_s, race_id)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (event["id"], participant_id, bike_number, self.clock(), planned_s, race_id),
        ).lastrowid
        self.conn.execute("DELETE FROM queue WHERE participant_id = ?", (participant_id,))
        self.conn.commit()
        # Revolutions made before the assignment do not count.
        self._last_revs[relay_id] = self.bikes[bike_number].revs
        if bike_number not in self._just_freed or self.bikes[bike_number].cadence_rpm() == 0:
            self._armed.add(relay_id)
        self._just_freed.discard(bike_number)
        return relay_id

    def extend(self, relay_id: int, seconds: int = 60) -> None:
        self._open_relay(relay_id)
        self.conn.execute("UPDATE relays SET planned_s = planned_s + ? WHERE id = ?", (seconds, relay_id))
        self.conn.commit()

    def stop(self, relay_id: int) -> None:
        """Finish a running relay now, or cancel one that has not started."""
        relay = self._open_relay(relay_id)
        now = self.clock()
        self._update(relay, now)  # count the last revolutions first
        relay = self._open_relay(relay_id)
        if relay["started_at"] is None:
            self.conn.execute("DELETE FROM relays WHERE id = ?", (relay_id,))
        else:
            self.conn.execute("UPDATE relays SET ended_at = ? WHERE id = ?", (now, relay_id))
            self._just_freed.add(relay["bike_number"])
        self._last_revs.pop(relay_id, None)
        self._armed.discard(relay_id)
        self.conn.commit()

    def start_now(self, relay_id: int) -> None:
        """Start an assigned relay now (race start): only later revolutions count."""
        relay = self._open_relay(relay_id)
        self.conn.execute("UPDATE relays SET started_at = ? WHERE id = ?", (self.clock(), relay_id))
        self.conn.commit()
        self._last_revs[relay_id] = self.bikes[relay["bike_number"]].revs

    def open_relays(self) -> dict[int, dict]:
        rows = self.conn.execute(
            "SELECT r.*, p.name FROM relays r JOIN participants p ON p.id = r.participant_id"
            " WHERE r.ended_at IS NULL")
        return {r["bike_number"]: dict(r) for r in rows}

    def tick(self) -> None:
        """Advance relays from the bike counters. Call it about twice a second."""
        try:
            event = store.active_event(self.conn)
        except ValueError:
            return
        now = self.clock()
        for relay in self.open_relays().values():
            self._update(relay, now)
        self.conn.commit()
        for relay in self.open_relays().values():
            if (relay["race_id"] is None and relay["started_at"] is not None
                    and now - relay["started_at"] >= relay["planned_s"]):
                self.conn.execute("UPDATE relays SET ended_at = ? WHERE id = ?", (now, relay["id"]))
                self._last_revs.pop(relay["id"], None)
                self._just_freed.add(relay["bike_number"])
        self.conn.commit()
        if store.is_running(event, now):
            self._auto_assign()

    # --- Internals --------------------------------------------------------

    def _update(self, relay: dict, now: float) -> None:
        bike = self.bikes[relay["bike_number"]]
        last = self._last_revs.setdefault(relay["id"], bike.revs)
        delta = bike.revs - last
        started_at = relay["started_at"]
        if started_at is None:
            if relay["race_id"] is not None and not self._race_started(relay["race_id"]):
                # Pedalling before the race start does not count.
                self._last_revs[relay["id"]] = bike.revs
                return
            if relay["race_id"] is None and relay["id"] not in self._armed:
                # Changeover: wait until the previous rider has stopped pedalling.
                self._last_revs[relay["id"]] = bike.revs
                if bike.cadence_rpm() == 0:
                    self._armed.add(relay["id"])
                return
            if delta <= 0:
                return
            self._armed.discard(relay["id"])
            started_at = now  # first pedal stroke: the relay starts, this revolution counts
        self._last_revs[relay["id"]] = bike.revs
        revs = relay["revs"] + delta
        # Distance grows with the rollout in force for each revolution,
        # so changing the rollout never rewrites distance already ridden.
        distance_m = relay["distance_m"] + delta * bike.rollout_m
        elapsed_s = now - started_at
        max_speed = relay["max_speed_kmh"]
        if elapsed_s >= bike.window_s:
            # Before that, the cadence window may still hold the previous rider's pulses.
            max_speed = max(max_speed, bike.speed_kmh())
        avg_cadence = revs / (elapsed_s / 60) if elapsed_s > 0 else 0.0
        self.conn.execute(
            "UPDATE relays SET started_at = ?, revs = ?, distance_m = ?, max_speed_kmh = ?,"
            " avg_cadence_rpm = ? WHERE id = ?",
            (started_at, revs, distance_m, max_speed, avg_cadence, relay["id"]))

    def _auto_assign(self) -> None:
        busy = self.open_relays()
        for number in range(1, NUM_BIKES + 1):
            if number in busy or number in self.reserved:
                continue
            waiting = self.queue()
            if not waiting:
                return
            self.assign(waiting[0]["participant_id"], number)

    def _check_team_member(self, race_id: int, bike_number: int, participant_id: int) -> None:
        entry = self.conn.execute(
            "SELECT team_id FROM race_entries WHERE race_id = ? AND bike_number = ?",
            (race_id, bike_number)).fetchone()
        if entry is not None and entry["team_id"] is not None:
            if store.get_participant(self.conn, participant_id)["team_id"] != entry["team_id"]:
                raise ValueError("Ce participant n'est pas dans l'équipe de ce vélo")

    def _race_started(self, race_id: int) -> bool:
        row = self.conn.execute("SELECT started_at FROM races WHERE id = ?", (race_id,)).fetchone()
        return row is not None and row[0] is not None

    def _open_relay(self, relay_id: int) -> dict:
        row = self.conn.execute(
            "SELECT r.*, p.name FROM relays r JOIN participants p ON p.id = r.participant_id"
            " WHERE r.id = ?", (relay_id,)).fetchone()
        if row is None:
            raise ValueError("Relais introuvable")
        if row["ended_at"] is not None:
            raise ValueError("Relais terminé")
        return dict(row)

    def _check_participant(self, participant_id: int, event: dict) -> None:
        if store.get_participant(self.conn, participant_id)["event_id"] != event["id"]:
            raise ValueError("Participant inconnu pour cet événement")

    def _in_queue(self, participant_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM queue WHERE participant_id = ?",
                                 (participant_id,)).fetchone() is not None

    def _riding(self, participant_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM relays WHERE participant_id = ? AND ended_at IS NULL",
                                 (participant_id,)).fetchone() is not None
