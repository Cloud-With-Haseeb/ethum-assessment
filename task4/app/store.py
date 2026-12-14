"""SQLite storage. One short-lived connection per call, so it is safe from request
threads and the worker thread. WAL mode lets readers and the writer coexist."""
import json
import sqlite3
import time
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id              TEXT PRIMARY KEY,           -- PRIMARY KEY = the idempotency guarantee
    type            TEXT NOT NULL,
    payload         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'delivered', 'failed')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_error      TEXT,
    next_attempt_at REAL NOT NULL,
    created_at      REAL NOT NULL,
    updated_at      REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_due ON events (status, next_attempt_at);
"""


class Store:
    def __init__(self, path):
        self.path = path
        with self._conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)  # autocommit
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    @staticmethod
    def _to_dict(row):
        if row is None:
            return None
        d = dict(row)
        d["payload"] = json.loads(d["payload"])
        return d

    def insert_event(self, event_id, type_, payload_json):
        """Atomically insert. Returns True if new, False if the id already existed.
        INSERT OR IGNORE on the PRIMARY KEY is a single atomic statement, so two
        simultaneous identical requests can never both insert."""
        now = time.time()
        with self._conn() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO events (id, type, payload, next_attempt_at, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (event_id, type_, payload_json, now, now, now),
            )
            return cur.rowcount == 1

    def get_event(self, event_id):
        with self._conn() as c:
            return self._to_dict(c.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone())

    def stats(self):
        counts = {"pending": 0, "delivered": 0, "failed": 0}
        with self._conn() as c:
            for row in c.execute("SELECT status, COUNT(*) AS n FROM events GROUP BY status"):
                counts[row["status"]] = row["n"]
        return counts

    def claim_due(self, lease_seconds=30.0):
        """Pick one due pending event and push its next_attempt_at forward by a lease,
        inside one write transaction. If the process dies mid-delivery, the event is
        still 'pending' and becomes due again once the lease expires."""
        now = time.time()
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                row = c.execute(
                    "SELECT * FROM events WHERE status = 'pending' AND next_attempt_at <= ? "
                    "ORDER BY next_attempt_at LIMIT 1", (now,)).fetchone()
                if row is not None:
                    c.execute("UPDATE events SET next_attempt_at = ?, updated_at = ? WHERE id = ?",
                              (now + lease_seconds, now, row["id"]))
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
        return self._to_dict(row)

    def record_attempt(self, event_id, status, error, next_attempt_at):
        """Increment attempts and store the outcome. error=None keeps the previous last_error."""
        with self._conn() as c:
            c.execute(
                "UPDATE events SET status = ?, attempts = attempts + 1, "
                "last_error = COALESCE(?, last_error), next_attempt_at = ?, updated_at = ? WHERE id = ?",
                (status, error, next_attempt_at, time.time(), event_id),
            )

    def recent_failures(self, limit=20):
        with self._conn() as c:
            rows = c.execute("SELECT * FROM events WHERE status = 'failed' "
                             "ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [self._to_dict(r) for r in rows]
