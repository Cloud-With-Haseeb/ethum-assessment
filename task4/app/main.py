import json
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from .llm import summarize_failures
from .store import Store
from .worker import DEFAULT_FORWARD_URL, Worker, make_http_forward


class EventIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=128)
    type: str = Field(min_length=1, max_length=128)
    payload: dict[str, Any]


def create_app(db_path=None, forward=None, start_worker=True, backoff_base=1.0,
               poll_interval=0.5, max_attempts=5):
    store = Store(db_path or os.getenv("DB_PATH", "events.db"))
    forward = forward or make_http_forward(os.getenv("FORWARD_URL", DEFAULT_FORWARD_URL))
    worker = Worker(store, forward, max_attempts=max_attempts,
                    backoff_base=backoff_base, poll_interval=poll_interval)

    @asynccontextmanager
    async def lifespan(_app):
        if start_worker:
            worker.start()
        yield
        if start_worker:
            worker.stop()

    app = FastAPI(title="Webhook Ingestion Service", lifespan=lifespan)
    app.state.store = store

    @app.post("/events")
    def post_event(event: EventIn, response: Response):
        # Only a DB insert happens here; forwarding is done by the background worker,
        # so this returns immediately.
        created = store.insert_event(event.id, event.type, json.dumps(event.payload))
        row = store.get_event(event.id)
        response.status_code = 202 if created else 200
        return {"id": row["id"], "status": row["status"], "duplicate": not created}

    @app.get("/stats")
    def stats():
        return store.stats()

    # NOTE: must be declared before /events/{event_id} or "failed" would match as an id.
    @app.get("/events/failed/summary")
    def failed_summary():
        failures = store.recent_failures(20)
        if not failures:
            return {"count": 0, "summary": "No failed events."}
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise HTTPException(503, "GEMINI_API_KEY is not set; cannot generate a summary.")
        try:
            text = summarize_failures(failures, api_key, os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
        except Exception as exc:
            raise HTTPException(502, f"LLM call failed: {type(exc).__name__}") from exc
        return {"count": len(failures), "summary": text}

    @app.get("/events/{event_id}")
    def get_event(event_id: str):
        row = store.get_event(event_id)
        if row is None:
            raise HTTPException(404, f"event '{event_id}' not found")
        return {k: row[k] for k in ("id", "type", "payload", "status", "attempts", "last_error",
                                    "created_at", "updated_at")}

    return app


app = create_app()
