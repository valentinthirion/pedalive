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
