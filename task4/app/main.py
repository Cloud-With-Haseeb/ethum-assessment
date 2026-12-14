# The web service. Run with:  uvicorn main:app --port 8000

import os
import threading
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

import database
import llm
import worker


# This describes what a valid POST body looks like. If it doesn't match,
# FastAPI automatically answers with a clear 422 error.
class EventIn(BaseModel):
    id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    payload: dict[str, Any]


@asynccontextmanager
async def lifespan(app):
    database.init_db()
    # start the background worker (daemon = it stops when the program stops)
    threading.Thread(target=worker.run_forever, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)


@app.post("/events")
def receive_event(event: EventIn, response: Response):
    # We only save to the database here, so this answers very fast.
    # The worker sends it to httpbin later.
    was_new = database.add_event(event.id, event.type, event.payload)
    saved = database.get_event(event.id)

    if was_new:
        response.status_code = 202     # "accepted"
    else:
        response.status_code = 200     # we already had it
    return {"id": saved["id"], "status": saved["status"], "duplicate": not was_new}


@app.get("/stats")
def stats():
    return database.get_stats()


# Bonus. This must come BEFORE "/events/{event_id}", otherwise the word
# "failed" would be treated as an event id.
@app.get("/events/failed/summary")
def failed_summary():
    failures = database.get_recent_failures(20)
    if len(failures) == 0:
        return {"count": 0, "summary": "No failed events."}

    api_key = os.getenv("GEMINI_API_KEY")      # the key lives on your computer, NOT in the code
    if not api_key:
        raise HTTPException(503, "Set the GEMINI_API_KEY environment variable first.")

    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    try:
        text = llm.summarize_failures(failures, api_key, model)
    except Exception as error:
        raise HTTPException(502, "The AI call failed: " + str(error))
    return {"count": len(failures), "summary": text}


@app.get("/events/{event_id}")
def get_event(event_id: str):
    event = database.get_event(event_id)
    if event is None:
        raise HTTPException(404, "Event not found: " + event_id)
    return {"id": event["id"], "type": event["type"], "payload": event["payload"],
            "status": event["status"], "attempts": event["attempts"],
            "last_error": event["last_error"]}