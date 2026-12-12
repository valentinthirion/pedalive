import sqlite3

import pytest

from pedalive.db import connect


def test_schema_and_initial_bikes():
    conn = connect(":memory:")
    bikes = conn.execute("SELECT number, rollout_m FROM bikes ORDER BY number").fetchall()
    assert [tuple(b) for b in bikes] == [(1, 6.0), (2, 6.0), (3, 6.0), (4, 6.0)]


def test_foreign_keys_enforced():
    conn = connect(":memory:")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO teams (event_id, name) VALUES (999, 'x')")


def test_connect_twice_keeps_data(tmp_path):
    path = str(tmp_path / "t.db")
    conn = connect(path)
    conn.execute("UPDATE bikes SET color = '#000000' WHERE number = 1")
    conn.commit()
    conn.close()
    assert connect(path).execute("SELECT color FROM bikes WHERE number = 1").fetchone()[0] == "#000000"
