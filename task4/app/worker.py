# The background worker: takes pending events from the database and sends them on.
# If sending fails it waits a bit (longer each time) and tries again, up to 5 times.

import random
import time

import httpx

import database

FORWARD_URL = "https://httpbin.org/status/200,500,503"
MAX_ATTEMPTS = 5


def backoff_seconds(attempt_number):
    # Wait longer after each failure: 1s, 2s, 4s, 8s ... (never more than 60s).
    # "Jitter" = we pick a random time between half and full of that wait,
    # so many failing events don't all retry at the exact same moment.
    wait = min(60, 2 ** (attempt_number - 1))
    return wait / 2 + random.random() * wait / 2


def send_event(event):
    # Sends the event. Returns None if it worked, or a text describing the error.
    try:
        response = httpx.post(FORWARD_URL, timeout=10, json={
            "id": event["id"], "type": event["type"], "payload": event["payload"]})
    except Exception as error:
        return "request failed: " + str(error)

    if response.status_code >= 400:
        return "HTTP " + str(response.status_code)
    return None


def process_event(event):
    # Makes ONE attempt for this event and saves what happened.
    attempts = event["attempts"] + 1
    error = send_event(event)

    if error is None:
        database.save_attempt(event["id"], "delivered", attempts, event["last_error"], time.time())
    elif attempts >= MAX_ATTEMPTS:
        database.save_attempt(event["id"], "failed", attempts, error, time.time())
    else:
        retry_at = time.time() + backoff_seconds(attempts)
        database.save_attempt(event["id"], "pending", attempts, error, retry_at)


def run_forever():
    # Runs in a background thread. Because events are stored in the database,
    # anything still "pending" after a restart is simply picked up again here.
    while True:
        try:
            event = database.get_next_due_event()
            if event is None:
                time.sleep(0.5)       # nothing to do, rest a little
            else:
                process_event(event)
        except Exception as error:
            print("worker problem:", error)
            time.sleep(1)