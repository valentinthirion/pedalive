"""SQLite storage: connection and schema."""

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, date TEXT NOT NULL,
  duration_min INTEGER NOT NULL DEFAULT 300, goal_km REAL,
  donations_eur REAL NOT NULL DEFAULT 0, relay_duration_s INTEGER NOT NULL DEFAULT 300,
  started_at REAL);
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  name TEXT NOT NULL, min_age INTEGER, max_age INTEGER);
CREATE TABLE IF NOT EXISTS teams (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id), name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS participants (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id), name TEXT NOT NULL,
  category_id INTEGER NOT NULL REFERENCES categories(id), team_id INTEGER REFERENCES teams(id));
CREATE TABLE IF NOT EXISTS bikes (
  number INTEGER PRIMARY KEY, color TEXT NOT NULL, rollout_m REAL NOT NULL);
CREATE TABLE IF NOT EXISTS queue (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  participant_id INTEGER NOT NULL UNIQUE REFERENCES participants(id));
CREATE TABLE IF NOT EXISTS races (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  kind TEXT NOT NULL CHECK (kind IN ('individual', 'team')), target_m REAL NOT NULL,
  created_at REAL NOT NULL, started_at REAL, ended_at REAL, winner_bike INTEGER);
CREATE TABLE IF NOT EXISTS race_entries (
  race_id INTEGER NOT NULL REFERENCES races(id),
  bike_number INTEGER NOT NULL REFERENCES bikes(number),
  participant_id INTEGER REFERENCES participants(id), team_id INTEGER REFERENCES teams(id),
  PRIMARY KEY (race_id, bike_number));
CREATE TABLE IF NOT EXISTS relays (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  participant_id INTEGER NOT NULL REFERENCES participants(id),
  bike_number INTEGER NOT NULL REFERENCES bikes(number),
  assigned_at REAL NOT NULL, started_at REAL, ended_at REAL, planned_s INTEGER NOT NULL,
  revs INTEGER NOT NULL DEFAULT 0, distance_m REAL NOT NULL DEFAULT 0,
  max_speed_kmh REAL NOT NULL DEFAULT 0, avg_cadence_rpm REAL NOT NULL DEFAULT 0,
  resistance INTEGER, race_id INTEGER REFERENCES races(id));
"""

INITIAL_BIKES = [(1, "#E53935"), (2, "#1E88E5"), (3, "#43A047"), (4, "#FDD835")]


def connect(path: str = "pedalive.db") -> sqlite3.Connection:
    """Open the database, creating the schema and the 4 bikes if needed."""
    # check_same_thread=False: the API test client runs the app in another thread.
    # The server itself only touches SQLite from the asyncio loop thread.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) FROM bikes").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO bikes (number, color, rollout_m) VALUES (?, ?, 6.0)", INITIAL_BIKES
        )
        conn.commit()
    return conn
