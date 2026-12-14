# ETHUM Dev Intern Assessment

Python 3.10+ for everything. One folder per task, each with its own tests.

```bash
pip install -r task4/requirements.txt    # only Task 4 needs third-party packages (pytest for all)
```

| Task | Run | Test |
|------|-----|------|
| 1. Rebuild the Word | `from solution import solution` (in `task1/`) | `cd task1 && python -m pytest -q` |
| 2. Rate limiter | `from rate_limiter import rejected, rejected_per_client` (in `task2/`) | `cd task2 && python -m pytest -q` |
| 3. Contact pipeline | `cd task3 && python pipeline.py contacts.csv` | `cd task3 && python -m pytest -q` |
| 4. Webhook service | `cd task4 && uvicorn app.main:app --port 8000` | `cd task4 && python -m pytest -q` |

---

## Task 1 - Rebuild the Word
Each letter appears once, so the rules must form a single chain. I build `next`/`prev` maps and
fail fast if a letter gets a second *different* successor or predecessor (duplicates are fine).
There must be exactly one letter with no predecessor (the head); I walk from it and compare the
length of the walk with the number of distinct letters. A shortfall means a cycle detached from
the chain. Malformed rules, self-loops (`A>A`) and empty input return `IMPOSSIBLE`.
**Time O(n)** over rules, **space O(26)**.

## Task 2 - Rate limiter
Per client, a deque holds the timestamps of *accepted* requests. Input is sorted, so old ones sit
at the left: pop while `dq[0] <= t - W` (window is `(t-W, t]`), then accept if `len(dq) < N`.
Rejected requests are never appended, so they don't count. Every timestamp is pushed and popped
at most once -> **O(n) total**; space is O(accepted requests still in window).

**Across multiple servers:** keep the window state in a shared store instead of process memory,
e.g. Redis with one sorted set per client (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD` in a single Lua
script so check-and-add is atomic) with a TTL of `W` so idle clients expire. If a Redis round trip
per request is too costly, shard clients across servers by consistent hashing on `client_id` (a
client always hits the same node), or use per-node counters with a small allowance and accept
slight over-limit.

## Task 3 - Contact pipeline
`python pipeline.py contacts.csv [--out-dir DIR]` writes `clean.csv` and `rejected.csv`.
Rows are streamed; each row is processed in its own `try/except`, so a malformed row is rejected
and the run continues. Order of checks: missing email -> invalid email -> invalid date.
Merge: records for one email are sorted oldest->newest and applied in turn; a non-empty value
overwrites, an empty one never does (newer row wins field by field, gaps are filled from older
rows). Ties on `updated_at` go to the later row in the file.

Sample result: 3 clean rows (John Smith, Ali Raza, Maria Lopez) and 4 rejected
(`2 invalid_email`, `7 invalid_email`, `9 invalid_date`, `10 missing_email`).

**How this changes for a 5 GB file:** input is already streamed, but I keep every valid row per
email until the end. For 5 GB I would: (1) merge incrementally, keeping only the current merged
record per email; (2) if unique emails still don't fit in RAM, hash-partition rows by email into N
temp files, merge each partition independently, and append to the output, or load into
SQLite/DuckDB keyed on `email` and merge via upsert; (3) write outputs incrementally and
optionally process partitions in parallel with `multiprocessing`.

## Task 4 - Webhook ingestion service
FastAPI + SQLite (WAL). `POST /events`, `GET /events/{id}`, `GET /stats`, plus the bonus
`GET /events/failed/summary`.

```bash
cd task4
pip install -r requirements.txt
uvicorn app.main:app --port 8000
curl -XPOST localhost:8000/events -H 'content-type: application/json' \
     -d '{"id":"evt_123","type":"lead.created","payload":{"name":"Ada"}}'   # 202, duplicate:false
# same command again -> 200, duplicate:true
curl localhost:8000/events/evt_123
curl localhost:8000/stats
```
Env vars: `DB_PATH` (default `events.db`), `FORWARD_URL` (default `https://httpbin.org/status/200,500,503`),
`GEMINI_API_KEY` / `GEMINI_MODEL` for the bonus endpoint (never commit the key).

- **Validation:** Pydantic model -> `422` with field-level details on a bad or non-JSON body.
- **Idempotency:** `id` is the table PRIMARY KEY and the insert is `INSERT OR IGNORE`, one atomic
  statement; `rowcount` says whether this call created the row. Concurrent identical requests
  can't both insert (tested with 20 threads released together). New -> `202`, duplicate -> `200` with `"duplicate": true`.
- **Fast POST:** the handler only writes to SQLite; a background worker thread forwards events.
- **Retries:** exponential backoff with jitter (base 1s, x2, cap 60s, delay uniform in `[d/2, d]`),
  max 5 attempts, then `failed`. `attempts` and `last_error` are stored on the row.
- **Restart safety:** state lives in SQLite. The worker claims an event by pushing `next_attempt_at`
  forward by a 30 s lease; if the process dies mid-delivery the event is still `pending` and is
  retried once the lease expires. Pending events are picked up automatically on startup.
- **Tests:** validation, idempotency (incl. concurrent), retry/backoff with the HTTP call mocked via
  `httpx.MockTransport`, restart, and end-to-end with a real worker thread.

**3 things I'd change before production:**
1. **Postgres + `SELECT ... FOR UPDATE SKIP LOCKED`** (or a real queue such as SQS/Redis Streams) instead of SQLite, so several instances and workers can run safely, with delivery in a separate worker process from the API.
2. **Delivery guarantees:** sign outgoing requests (HMAC) and send the event id as an idempotency key so receivers can dedupe (delivery is at-least-once); add a dead-letter/replay endpoint for `failed` events; honour `Retry-After` and circuit-break a down destination.
3. **Auth, limits, observability:** authenticate producers, cap body size, rate-limit `POST /events`, add structured logs, metrics (queue depth, attempts, failure rate) and alerts, and run a bounded pool of concurrent workers.
