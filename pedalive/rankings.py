"""Event totals and rankings (by category, by team, speed record)."""


def totals(conn, event_id: int) -> dict:
    """Total distance and number of started relays (running ones included)."""
    row = conn.execute(
        "SELECT COALESCE(SUM(distance_m), 0) AS distance_m, COUNT(*) AS relay_count"
        " FROM relays WHERE event_id = ? AND started_at IS NOT NULL", (event_id,)).fetchone()
    return {"distance_km": row["distance_m"] / 1000, "relay_count": row["relay_count"]}


def rankings(conn, event_id: int, limit: int = 10) -> dict:
    categories = []
    for cat in conn.execute("SELECT id, name FROM categories WHERE event_id = ? ORDER BY id", (event_id,)):
        rows = conn.execute(
            "SELECT p.name, SUM(r.distance_m) AS distance_m FROM relays r"
            " JOIN participants p ON p.id = r.participant_id"
            " WHERE p.category_id = ? AND r.started_at IS NOT NULL"
            " GROUP BY p.id ORDER BY distance_m DESC, p.name LIMIT ?", (cat["id"], limit))
        categories.append({"category": cat["name"], "rows": [dict(r) for r in rows]})
    teams = conn.execute(
        "SELECT t.name, COALESCE(SUM(r.distance_m), 0) AS distance_m FROM teams t"
        " LEFT JOIN participants p ON p.team_id = t.id"
        " LEFT JOIN relays r ON r.participant_id = p.id AND r.started_at IS NOT NULL"
        " WHERE t.event_id = ? GROUP BY t.id ORDER BY distance_m DESC, t.name LIMIT ?",
        (event_id, limit))
    speed = conn.execute(
        "SELECT p.name, MAX(r.max_speed_kmh) AS max_speed_kmh FROM relays r"
        " JOIN participants p ON p.id = r.participant_id"
        " WHERE r.event_id = ? AND r.started_at IS NOT NULL"
        " GROUP BY p.id ORDER BY max_speed_kmh DESC, p.name LIMIT ?", (event_id, limit))
    return {
        "categories": categories,
        "teams": [dict(r) for r in teams],
        "speed": [dict(r) for r in speed],
    }
