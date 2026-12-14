import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import Store
from app.worker import ForwardError, backoff_delay, make_http_forward, process_event

BODY = {"id": "evt_1", "type": "lead.created", "payload": {"name": "x"}}


@pytest.fixture
def client(tmp_path):
    app = create_app(db_path=str(tmp_path / "t.db"), start_worker=False,
                     forward=lambda e: None)
    with TestClient(app) as c:
        yield c


# ---------- validation ----------
@pytest.mark.parametrize("bad", [
    {}, {"id": "a"}, {"id": "", "type": "t", "payload": {}},
    {"id": "a", "type": "t", "payload": "not-an-object"}, {"id": 5, "type": "t", "payload": {}},
])
def test_bad_body_is_4xx(client, bad):
    assert client.post("/events", json=bad).status_code == 422


def test_invalid_json_is_4xx(client):
    r = client.post("/events", content="{nope", headers={"content-type": "application/json"})
    assert 400 <= r.status_code < 500


# ---------- idempotency ----------
def test_duplicate_is_stored_once_and_flagged(client):
    first = client.post("/events", json=BODY)
    second = client.post("/events", json=BODY)
    assert first.status_code == 202 and first.json()["duplicate"] is False
    assert second.status_code == 200 and second.json()["duplicate"] is True
    assert client.get("/stats").json() == {"pending": 1, "delivered": 0, "failed": 0}


def test_concurrent_identical_inserts_store_once(tmp_path):
    store = Store(str(tmp_path / "c.db"))
    n, barrier, results = 20, threading.Barrier(20), []

    def go():
        barrier.wait()  # release all threads at the same instant
        results.append(store.insert_event("evt_race", "t", "{}"))

    threads = [threading.Thread(target=go) for _ in range(n)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count(True) == 1 and results.count(False) == n - 1
    assert store.stats()["pending"] == 1


def test_get_and_404(client):
    client.post("/events", json=BODY)
    got = client.get("/events/evt_1").json()
    assert got["status"] == "pending" and got["attempts"] == 0 and got["payload"] == {"name": "x"}
    assert client.get("/events/nope").status_code == 404


# ---------- retry logic (HTTP mocked) ----------
def _failing_forward(status):
    transport = httpx.MockTransport(lambda req: httpx.Response(status))
    return make_http_forward("http://mock/status", client=httpx.Client(transport=transport))


def test_backoff_grows_is_jittered_and_capped():
    assert backoff_delay(1, base=1, rng=lambda: 0) == 0.5
    assert backoff_delay(1, base=1, rng=lambda: 1) == 1.0
    assert backoff_delay(3, base=1, rng=lambda: 1) == 4.0
    assert backoff_delay(20, base=1, cap=60, rng=lambda: 1) == 60.0


def test_retries_then_marks_failed_after_5_attempts(tmp_path):
    store = Store(str(tmp_path / "r.db"))
    store.insert_event("e", "t", "{}")
    forward = _failing_forward(503)
    for i in range(5):
        process_event(store, store.get_event("e"), forward, max_attempts=5)
        ev = store.get_event("e")
        assert ev["attempts"] == i + 1
        assert ev["status"] == ("pending" if i < 4 else "failed")
    assert ev["last_error"] == "ForwardError: HTTP 503"
    assert store.stats() == {"pending": 0, "delivered": 0, "failed": 1}


def test_retry_schedules_future_attempt(tmp_path):
    store = Store(str(tmp_path / "s.db"))
    store.insert_event("e", "t", "{}")
    process_event(store, store.get_event("e"), _failing_forward(500), backoff_base=10, rng=lambda: 0)
    with store._conn() as c:
        nxt = c.execute("SELECT next_attempt_at FROM events").fetchone()[0]
    assert 4.5 < nxt - time.time() <= 5.1  # base 10, attempt 1, jitter 0 -> 5s
    assert store.claim_due() is None        # not due yet


def test_success_after_failures_is_delivered(tmp_path):
    store = Store(str(tmp_path / "ok.db"))
    store.insert_event("e", "t", "{}")
    calls = []

    def flaky(event):
        calls.append(1)
        if len(calls) < 3:
            raise ForwardError("HTTP 500")

    for _ in range(3):
        process_event(store, store.get_event("e"), flaky)
    ev = store.get_event("e")
    assert ev["status"] == "delivered" and ev["attempts"] == 3


# ---------- restart + end to end ----------
def test_pending_events_survive_restart(tmp_path):
    path = str(tmp_path / "restart.db")
    Store(path).insert_event("e", "t", "{}")
    reopened = Store(path)  # simulates a process restart
    assert reopened.claim_due()["id"] == "e"


def test_end_to_end_with_real_worker_thread(tmp_path):
    calls = []

    def flaky(event):
        calls.append(1)
        if len(calls) < 3:
            raise ForwardError("HTTP 503")

    app = create_app(db_path=str(tmp_path / "e2e.db"), forward=flaky,
                     backoff_base=0.01, poll_interval=0.02)
    with TestClient(app) as c:
        assert c.post("/events", json=BODY).status_code == 202
        deadline = time.time() + 5
        while time.time() < deadline and c.get("/events/evt_1").json()["status"] != "delivered":
            time.sleep(0.05)
        ev = c.get("/events/evt_1").json()
    assert ev["status"] == "delivered" and ev["attempts"] == 3
