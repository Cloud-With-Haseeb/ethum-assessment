"""Background delivery worker: forwards events, retries with exponential backoff + jitter."""
import logging
import random
import threading
import time

import httpx

log = logging.getLogger("worker")
DEFAULT_FORWARD_URL = "https://httpbin.org/status/200,500,503"


class ForwardError(Exception):
    pass


def make_http_forward(url=DEFAULT_FORWARD_URL, client=None):
    """Return forward(event) that POSTs the event and raises ForwardError on failure."""
    client = client or httpx.Client(timeout=10)

    def forward(event):
        try:
            resp = client.post(url, json={"id": event["id"], "type": event["type"],
                                          "payload": event["payload"]})
        except httpx.HTTPError as exc:
            raise ForwardError(f"{type(exc).__name__}: {exc}") from exc
        if not 200 <= resp.status_code < 300:
            raise ForwardError(f"HTTP {resp.status_code}")

    return forward


def backoff_delay(attempt, base=1.0, cap=60.0, rng=random.random):
    """Delay after failed attempt number `attempt` (1-based): exponential, capped,
    with 'equal jitter' -> uniformly in [d/2, d] so retries don't synchronise."""
    d = min(cap, base * 2 ** (attempt - 1))
    return d / 2 + rng() * d / 2


def process_event(store, event, forward, max_attempts=5, backoff_base=1.0, rng=random.random):
    """Make one delivery attempt and persist the result."""
    attempt = event["attempts"] + 1
    try:
        forward(event)
    except Exception as exc:  # any failure counts as a failed attempt
        error = f"{type(exc).__name__}: {exc}"[:500]
        if attempt >= max_attempts:
            store.record_attempt(event["id"], "failed", error, time.time())
        else:
            delay = backoff_delay(attempt, base=backoff_base, rng=rng)
            store.record_attempt(event["id"], "pending", error, time.time() + delay)
    else:
        store.record_attempt(event["id"], "delivered", None, time.time())


class Worker:
    def __init__(self, store, forward, max_attempts=5, backoff_base=1.0,
                 poll_interval=0.5, lease_seconds=30.0):
        self.store, self.forward = store, forward
        self.max_attempts, self.backoff_base = max_attempts, backoff_base
        self.poll_interval, self.lease_seconds = poll_interval, lease_seconds
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="delivery-worker", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self):
        # On restart nothing special is needed: pending rows live in SQLite and are
        # picked up by claim_due() as soon as they are due.
        while not self._stop.is_set():
            try:
                event = self.store.claim_due(self.lease_seconds)
                if event is None:
                    self._stop.wait(self.poll_interval)
                    continue
                process_event(self.store, event, self.forward, self.max_attempts, self.backoff_base)
            except Exception:
                log.exception("worker loop error")
                self._stop.wait(self.poll_interval)