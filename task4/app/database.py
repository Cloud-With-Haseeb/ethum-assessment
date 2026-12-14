# All the code that talks to the SQLite database lives here.
# Every function opens the database, does one job, and closes it again.

import json
import sqlite3
import time

DB_PATH = "events.db"


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)   # wait up to 10s if another thread is writing
    conn.row_factory = sqlite3.Row                # lets us read columns by name
    return conn


def init_db():
    conn = connect()
    # "id TEXT PRIMARY KEY" means the database itself refuses two events with the same id.
    # That is what keeps us safe even when two identical requests arrive at the same moment.
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id            TEXT PRIMARY KEY,
            type          TEXT NOT NULL,
            payload       TEXT NOT NULL,
            status        TEXT NOT NULL DEFAULT 'pending',
            attempts      INTEGER NOT NULL DEFAULT 0,
            last_error    TEXT,
            next_try_at   REAL NOT NULL,
            updated_at    REAL NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def row_to_dict(row):
    if row is None:
        return None
    event = dict(row)
    event["payload"] = json.loads(event["payload"])   # text back into a real dictionary
    return event


def add_event(event_id, event_type, payload):
    # Returns True if the event is new, False if the id was already stored.
    now = time.time()
    conn = connect()
    # "INSERT OR IGNORE" = if the id already exists, silently do nothing.
    cursor = conn.execute(
        "INSERT OR IGNORE INTO events (id, type, payload, next_try_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (event_id, event_type, json.dumps(payload), now, now))
    conn.commit()
    was_new = cursor.rowcount == 1     # 1 row added = new, 0 rows added = duplicate
    conn.close()
    return was_new


def get_event(event_id):
    conn = connect()
    row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    conn.close()
    return row_to_dict(row)


def get_stats():
    stats = {"pending": 0, "delivered": 0, "failed": 0}
    conn = connect()
    rows = conn.execute("SELECT status, COUNT(*) AS total FROM events GROUP BY status").fetchall()
    conn.close()
    for row in rows:
        stats[row["status"]] = row["total"]
    return stats


def get_next_due_event():
    # the oldest pending event whose waiting time is over (or None)
    conn = connect()
    row = conn.execute(
        "SELECT * FROM events WHERE status = 'pending' AND next_try_at <= ? "
        "ORDER BY next_try_at LIMIT 1", (time.time(),)).fetchone()
    conn.close()
    return row_to_dict(row)


def save_attempt(event_id, status, attempts, last_error, next_try_at):
    conn = connect()
    conn.execute(
        "UPDATE events SET status = ?, attempts = ?, last_error = ?, "
        "next_try_at = ?, updated_at = ? WHERE id = ?",
        (status, attempts, last_error, next_try_at, time.time(), event_id))
    conn.commit()
    conn.close()


def get_recent_failures(limit=20):
    conn = connect()
    rows = conn.execute(
        "SELECT * FROM events WHERE status = 'failed' ORDER BY updated_at DESC LIMIT ?",
        (limit,)).fetchall()
    conn.close()
    return [row_to_dict(row) for row in rows]