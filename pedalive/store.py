"""Data access: events, categories, teams, participants, bikes.

Every function takes the connection first. Rows are returned as dicts.
Errors are ValueError with a French message: the API shows it as is.
"""

import sqlite3

DEFAULT_CATEGORIES = [("Enfants", None, 11), ("Ados", 12, 17), ("Adultes", 18, None)]

# Whitelists: the only column names ever put into an UPDATE statement.
EVENT_FIELDS = {"name", "date", "duration_min", "goal_km", "donations_eur", "relay_duration_s"}
CATEGORY_FIELDS = {"name", "min_age", "max_age"}


def _update(conn: sqlite3.Connection, table: str, key: str, key_value, allowed: set, fields: dict) -> None:
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"Champ non modifiable : {', '.join(sorted(unknown))}")
    if not fields:
        return
    assignments = ", ".join(f"{name} = ?" for name in fields)
    conn.execute(f"UPDATE {table} SET {assignments} WHERE {key} = ?", (*fields.values(), key_value))
    conn.commit()


# --- Events ---------------------------------------------------------------

def create_event(conn, name: str, date: str, duration_min: int = 300,
                 goal_km: float | None = None, relay_duration_s: int = 300) -> int:
    event_id = conn.execute(
        "INSERT INTO events (name, date, duration_min, goal_km, relay_duration_s) VALUES (?, ?, ?, ?, ?)",
        (name, date, duration_min, goal_km, relay_duration_s),
    ).lastrowid
    conn.executemany(
        "INSERT INTO categories (event_id, name, min_age, max_age) VALUES (?, ?, ?, ?)",
        [(event_id, *c) for c in DEFAULT_CATEGORIES],
    )
    conn.commit()
    return event_id


def list_events(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM events ORDER BY id")]


def get_event(conn, event_id: int) -> dict:
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise ValueError("Événement introuvable")
    return dict(row)


def update_event(conn, event_id: int, **fields) -> None:
    get_event(conn, event_id)
    _update(conn, "events", "id", event_id, EVENT_FIELDS, fields)


def set_active_event(conn, event_id: int) -> None:
    get_event(conn, event_id)
    if conn.execute("SELECT 1 FROM relays WHERE ended_at IS NULL").fetchone():
        raise ValueError("Des relais sont en cours")
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('active_event_id', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (str(event_id),),
    )
    conn.commit()


def active_event(conn) -> dict:
    row = conn.execute("SELECT value FROM settings WHERE key = 'active_event_id'").fetchone()
    if row is None:
        raise ValueError("Aucun événement actif")
    return get_event(conn, int(row[0]))


def start_event(conn, event_id: int, now: float) -> None:
    if get_event(conn, event_id)["started_at"] is not None:
        raise ValueError("L'événement a déjà démarré")
    conn.execute("UPDATE events SET started_at = ? WHERE id = ?", (now, event_id))
    conn.commit()


def remaining_s(event: dict, now: float) -> float:
    duration_s = event["duration_min"] * 60
    if event["started_at"] is None:
        return duration_s
    return max(0.0, event["started_at"] + duration_s - now)


def is_running(event: dict, now: float) -> bool:
    return event["started_at"] is not None and remaining_s(event, now) > 0


# --- Categories -----------------------------------------------------------

def list_categories(conn, event_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM categories WHERE event_id = ? ORDER BY id", (event_id,))
    return [dict(r) for r in rows]


def create_category(conn, event_id: int, name: str, min_age: int | None = None,
                    max_age: int | None = None) -> int:
    get_event(conn, event_id)
    category_id = conn.execute(
        "INSERT INTO categories (event_id, name, min_age, max_age) VALUES (?, ?, ?, ?)",
        (event_id, name, min_age, max_age),
    ).lastrowid
    conn.commit()
    return category_id


def update_category(conn, category_id: int, **fields) -> None:
    if conn.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone() is None:
        raise ValueError("Catégorie introuvable")
    _update(conn, "categories", "id", category_id, CATEGORY_FIELDS, fields)


# --- Teams and participants ----------------------------------------------

def create_team(conn, event_id: int, name: str) -> int:
    get_event(conn, event_id)
    name = name.strip()
    if not name:
        raise ValueError("Nom obligatoire")
    team_id = conn.execute(
        "INSERT INTO teams (event_id, name) VALUES (?, ?)", (event_id, name)
    ).lastrowid
    conn.commit()
    return team_id


def list_teams(conn, event_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM teams WHERE event_id = ? ORDER BY id", (event_id,))
    return [dict(r) for r in rows]


def create_participant(conn, event_id: int, name: str, category_id: int,
                       team_id: int | None = None) -> int:
    name = name.strip()
    if not name:
        raise ValueError("Nom obligatoire")
    if conn.execute("SELECT 1 FROM categories WHERE id = ? AND event_id = ?",
                    (category_id, event_id)).fetchone() is None:
        raise ValueError("Catégorie inconnue pour cet événement")
    if team_id is not None and conn.execute(
            "SELECT 1 FROM teams WHERE id = ? AND event_id = ?", (team_id, event_id)).fetchone() is None:
        raise ValueError("Équipe inconnue pour cet événement")
    participant_id = conn.execute(
        "INSERT INTO participants (event_id, name, category_id, team_id) VALUES (?, ?, ?, ?)",
        (event_id, name, category_id, team_id),
    ).lastrowid
    conn.commit()
    return participant_id


_PARTICIPANT_SELECT = """
    SELECT p.*, c.name AS category_name, t.name AS team_name
    FROM participants p
    JOIN categories c ON c.id = p.category_id
    LEFT JOIN teams t ON t.id = p.team_id
"""


def get_participant(conn, participant_id: int) -> dict:
    row = conn.execute(_PARTICIPANT_SELECT + " WHERE p.id = ?", (participant_id,)).fetchone()
    if row is None:
        raise ValueError("Participant introuvable")
    return dict(row)


def list_participants(conn, event_id: int) -> list[dict]:
    rows = conn.execute(_PARTICIPANT_SELECT + " WHERE p.event_id = ? ORDER BY p.id", (event_id,))
    return [dict(r) for r in rows]


# --- Bikes ----------------------------------------------------------------

def list_bikes(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM bikes ORDER BY number")]


def update_bike(conn, number: int, color: str | None = None, rollout_m: float | None = None) -> None:
    if conn.execute("SELECT 1 FROM bikes WHERE number = ?", (number,)).fetchone() is None:
        raise ValueError("Vélo inconnu")
    if rollout_m is not None and not rollout_m > 0:
        raise ValueError("Développement invalide")
    fields = {k: v for k, v in (("color", color), ("rollout_m", rollout_m)) if v is not None}
    _update(conn, "bikes", "number", number, {"color", "rollout_m"}, fields)
