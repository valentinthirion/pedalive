"""Races: 2 to 4 riders, first to the target distance wins.

Individual race: one rider per bike. Team race: the members of a team take
turns on the same bike; the team's distance is the sum of their race relays.
"""

import time
from collections.abc import Callable

from pedalive import NUM_BIKES, store
from pedalive.relays import RelayManager

KINDS = ("individual", "team")
SHOW_RESULT_S = 30  # a finished race stays in current() this long, for the big screen


class RaceManager:
    def __init__(self, conn, relays: RelayManager, clock: Callable[[], float] = time.time):
        self.conn = conn
        self.relays = relays
        self.clock = clock
        race = self._open_race()
        if race is not None:  # server restart during a race: keep its bikes reserved
            for entry in self._entries(race["id"]):
                relays.reserved[entry["bike_number"]] = race["id"]

    def prepare(self, kind: str, target_m: float, entries: list[dict]) -> int:
        event = store.active_event(self.conn)
        if not store.is_running(event, self.clock()):
            raise ValueError("L'événement n'est pas en cours")
        if self._open_race() is not None:
            raise ValueError("Une course est déjà en cours")
        if kind not in KINDS:
            raise ValueError("Type de course inconnu")
        if not target_m or target_m <= 0:
            raise ValueError("Distance cible invalide")
        if not 2 <= len(entries) <= NUM_BIKES:
            raise ValueError(f"Une course se joue à 2 à {NUM_BIKES} coureurs")
        bike_numbers = [e["bike_number"] for e in entries]
        if len(set(bike_numbers)) != len(bike_numbers):
            raise ValueError("Vélos en double")
        if any(not 1 <= n <= NUM_BIKES for n in bike_numbers):
            raise ValueError("Vélo inconnu")
        self._check_entries(kind, entries, event, bike_numbers)

        now = self.clock()
        race_id = self.conn.execute(
            "INSERT INTO races (event_id, kind, target_m, created_at) VALUES (?, ?, ?, ?)",
            (event["id"], kind, target_m, now)).lastrowid
        self.conn.executemany(
            "INSERT INTO race_entries (race_id, bike_number, participant_id, team_id) VALUES (?, ?, ?, ?)",
            [(race_id, e["bike_number"], e.get("participant_id"), e.get("team_id")) for e in entries])
        self.conn.commit()
        open_relays = self.relays.open_relays()
        bumped = []  # assigned but not started: they get their place back
        for number in bike_numbers:
            if number in open_relays:
                relay = open_relays[number]
                self.relays.stop(relay["id"])
                if relay["started_at"] is None and relay["race_id"] is None:
                    bumped.append(relay["participant_id"])
            self.relays.reserved[number] = race_id
        for participant_id in reversed(bumped):
            self.relays.enqueue_first(participant_id)
        if kind == "individual":
            for entry in entries:
                self.relays.assign(entry["participant_id"], entry["bike_number"])
        return race_id

    def start(self) -> None:
        race = self._open_race()
        if race is None:
            raise ValueError("Aucune course préparée")
        if race["started_at"] is not None:
            raise ValueError("La course a déjà démarré")
        self.conn.execute("UPDATE races SET started_at = ? WHERE id = ?", (self.clock(), race["id"]))
        self.conn.commit()
        for relay in self.relays.open_relays().values():
            if relay["race_id"] == race["id"]:
                self.relays.start_now(relay["id"])

    def cancel(self) -> None:
        """Stop the race without a winner. Distance already ridden still counts."""
        race = self._open_race()
        if race is None:
            raise ValueError("Aucune course en cours")
        self._finish(race, None)

    def tick(self) -> None:
        race = self._open_race()
        if race is None or race["started_at"] is None:
            return
        entries = self._entries(race["id"])
        finishers = [e for e in entries if e["distance_m"] >= race["target_m"]]
        if finishers:
            # Larger distance first, then lower bike number.
            winner = min(finishers, key=lambda e: (-e["distance_m"], e["bike_number"]))
            self._finish(race, winner["bike_number"])

    def history(self) -> list[dict]:
        """Races of the active event, with entries and distances."""
        event = store.active_event(self.conn)
        races = [dict(r) for r in self.conn.execute(
            "SELECT * FROM races WHERE event_id = ? ORDER BY id", (event["id"],))]
        for race in races:
            race["entries"] = self._entries(race["id"])
        return races

    def current(self) -> dict | None:
        race = self._open_race()
        if race is None:
            row = self.conn.execute(
                "SELECT * FROM races WHERE ended_at >= ? ORDER BY ended_at DESC LIMIT 1",
                (self.clock() - SHOW_RESULT_S,)).fetchone()
            if row is None:
                return None
            race = dict(row)
        race["entries"] = self._entries(race["id"])
        return race

    # --- Internals --------------------------------------------------------

    def _check_entries(self, kind: str, entries: list[dict], event: dict, bike_numbers: list[int]) -> None:
        key = "participant_id" if kind == "individual" else "team_id"
        ids = [e.get(key) for e in entries]
        if len(set(ids)) != len(ids):
            raise ValueError("Participant en double" if kind == "individual" else "Équipe en double")
        open_relays = self.relays.open_relays()
        for entry in entries:
            if kind == "individual":
                participant = store.get_participant(self.conn, entry.get("participant_id") or 0)
                if participant["event_id"] != event["id"]:
                    raise ValueError("Participant inconnu pour cet événement")
                riding_elsewhere = any(
                    r["participant_id"] == participant["id"] and n not in bike_numbers
                    for n, r in open_relays.items())
                if riding_elsewhere:
                    raise ValueError(f"{participant['name']} roule déjà sur un autre vélo")
            else:
                team = self.conn.execute("SELECT 1 FROM teams WHERE id = ? AND event_id = ?",
                                         (entry.get("team_id"), event["id"])).fetchone()
                if team is None:
                    raise ValueError("Équipe inconnue pour cet événement")

    def _finish(self, race: dict, winner_bike: int | None) -> None:
        for relay in self.relays.open_relays().values():
            if relay["race_id"] == race["id"]:
                self.relays.stop(relay["id"])
        self.conn.execute("UPDATE races SET ended_at = ?, winner_bike = ? WHERE id = ?",
                          (self.clock(), winner_bike, race["id"]))
        self.conn.commit()
        for number in [n for n, rid in self.relays.reserved.items() if rid == race["id"]]:
            del self.relays.reserved[number]

    def _open_race(self) -> dict | None:
        row = self.conn.execute("SELECT * FROM races WHERE ended_at IS NULL").fetchone()
        return dict(row) if row else None

    def _entries(self, race_id: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT e.bike_number, e.participant_id, e.team_id,"
            " COALESCE(t.name, p.name) AS name,"
            " (SELECT COALESCE(SUM(r.distance_m), 0) FROM relays r"
            "   WHERE r.race_id = e.race_id AND r.bike_number = e.bike_number) AS distance_m"
            " FROM race_entries e"
            " LEFT JOIN participants p ON p.id = e.participant_id"
            " LEFT JOIN teams t ON t.id = e.team_id"
            " WHERE e.race_id = ? ORDER BY e.bike_number", (race_id,))
        return [dict(r) for r in rows]
