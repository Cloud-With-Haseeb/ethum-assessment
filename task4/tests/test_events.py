import threading

import httpx
import pytest
from fastapi.testclient import TestClient

import database
import main
import worker

GOOD_EVENT = {"id": "evt_1", "type": "lead.created", "payload": {"name": "Ada"}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    # every test gets its own empty database file
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    database.init_db()
    return TestClient(main.app)     # (no "with": so the background worker is NOT started)


def fake_post(status_code):
    # makes a pretend httpx.post that always answers with this status code
    def post(url, **kwargs):
        return httpx.Response(status_code)
    return post


# ---------- validation ----------
@pytest.mark.parametrize("bad_body", [
    {},
    {"id": "a"},
    {"id": "", "type": "t", "payload": {}},
    {"id": "a", "type": "t", "payload": "text instead of object"},
])
def test_bad_body_gives_4xx(client, bad_body):
    assert client.post("/events", json=bad_body).status_code == 422


# ---------- idempotency ----------
def test_same_id_twice_is_stored_once(client):
    first = client.post("/events", json=GOOD_EVENT)
    second = client.post("/events", json=GOOD_EVENT)
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True
    assert client.get("/stats").json()["pending"] == 1


def test_same_id_at_the_same_time_is_stored_once(client):
    results = []
    start_together = threading.Barrier(20)

    def send():
        start_together.wait()        # all 20 threads go at the same moment
        results.append(database.add_event("evt_race", "t", {}))

    threads = [threading.Thread(target=send) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count(True) == 1      # exactly one "new"
    assert results.count(False) == 19    # everybody else "duplicate"
    assert database.get_stats()["pending"] == 1


# ---------- reading events ----------
def test_get_event_and_404(client):
    client.post("/events", json=GOOD_EVENT)
    event = client.get("/events/evt_1").json()
    assert event["status"] == "pending"
    assert event["attempts"] == 0
    assert event["payload"] == {"name": "Ada"}
    assert client.get("/events/does_not_exist").status_code == 404


# ---------- retry logic (the HTTP call is faked) ----------
def test_backoff_gets_longer_and_stops_at_60(client):
    assert 0.5 <= worker.backoff_seconds(1) <= 1.0
    assert 2.0 <= worker.backoff_seconds(3) <= 4.0
    assert 30 <= worker.backoff_seconds(20) <= 60


def test_event_fails_after_5_attempts(client, monkeypatch):
    monkeypatch.setattr(worker.httpx, "post", fake_post(503))
    client.post("/events", json=GOOD_EVENT)

    for attempt in range(1, 6):
        worker.process_event(database.get_event("evt_1"))
        event = database.get_event("evt_1")
        assert event["attempts"] == attempt
        if attempt < 5:
            assert event["status"] == "pending"

    assert event["status"] == "failed"
    assert event["last_error"] == "HTTP 503"
    assert client.get("/stats").json() == {"pending": 0, "delivered": 0, "failed": 1}


def test_event_is_delivered_after_two_failures(client, monkeypatch):
    answers = [500, 503, 200]

    def post(url, **kwargs):
        return httpx.Response(answers.pop(0))

    monkeypatch.setattr(worker.httpx, "post", post)
    client.post("/events", json=GOOD_EVENT)
    for _ in range(3):
        worker.process_event(database.get_event("evt_1"))

    event = database.get_event("evt_1")
    assert event["status"] == "delivered"
    assert event["attempts"] == 3


def test_failed_attempt_waits_before_next_try(client, monkeypatch):
    monkeypatch.setattr(worker.httpx, "post", fake_post(500))
    client.post("/events", json=GOOD_EVENT)
    worker.process_event(database.get_event("evt_1"))
    assert database.get_next_due_event() is None     # still waiting, not due yet


# ---------- restart ----------
def test_pending_event_survives_restart(client):
    client.post("/events", json=GOOD_EVENT)
    database.init_db()                    # what happens when the program starts again
    assert database.get_next_due_event()["id"] == "evt_1"


# ---------- bonus endpoint ----------
def test_summary_without_failures_or_key(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert client.get("/events/failed/summary").json()["count"] == 0

    monkeypatch.setattr(worker.httpx, "post", fake_post(500))
    client.post("/events", json=GOOD_EVENT)
    for _ in range(5):
        worker.process_event(database.get_event("evt_1"))
    assert client.get("/events/failed/summary").status_code == 503   # key missing


# ---------- bonus: llm.py with a fake Gemini answer ----------
def test_llm_summary_uses_gemini_reply(monkeypatch):
    import llm
    sent = {}

    def fake_gemini_post(url, **kwargs):
        sent["url"] = url
        sent["key"] = kwargs["headers"]["x-goog-api-key"]
        body = {"candidates": [{"content": {"parts": [{"text": " All events failed with HTTP 503. "}]}}]}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(llm.httpx, "post", fake_gemini_post)
    failures = [{"id": "e1", "type": "t", "attempts": 5, "last_error": "HTTP 503"}]
    assert llm.summarize_failures(failures, "my-key") == "All events failed with HTTP 503."
    assert sent["key"] == "my-key"
    assert "gemini-2.5-flash" in sent["url"]