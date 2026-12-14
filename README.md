# ETHUM Dev Intern Assessment

Python 3.10 or newer. One folder per task, each with its own tests.

```bash
pip install -r task4/requirements.txt     # installs fastapi, uvicorn, httpx, pytest
```

Run all tests at once from the repo root (uses `pytest.ini`):

```bash
python -m pytest -q
```

| Task | How to run | How to test |
|------|-----------|-------------|
| 1. Rebuild the Word | `cd task1` then `python -c "from solution import solution; print(solution(['P>E','E>R','R>U']))"` | `cd task1 && python -m pytest -q` |
| 2. API Rate Limiter | `cd task2` then `python -c "from rate_limiter import rejected; print(rejected([1,1,1,2,3,4,5,6], 3, 3))"` | `cd task2 && python -m pytest -q` |
| 3. Contact Pipeline | `cd task3 && python pipeline.py contacts.csv` (creates `clean.csv` and `rejected.csv`) | `cd task3 && python -m pytest -q` |
| 4. Webhook Service | `cd task4/app && uvicorn main:app --port 8000` | `cd task4 && python -m pytest -q` |

---

## Task 1 - Rebuild the Word
Each rule says which letter comes right after another. I keep two dictionaries (the letter after
each letter, and the letter before each letter). While reading the rules I return `IMPOSSIBLE` if a
letter gets two different neighbours on the same side. Then I find the one letter with no letter
before it, follow the chain from there and build the word. If the word is shorter than the number
of distinct letters, some letters are in a separate chain or a cycle, so the result is `IMPOSSIBLE`.

**Time: O(n)** (each rule is read once, then one walk of at most 26 letters). Space: O(26).

## Task 2 - API Rate Limiter
For each client I keep a deque (a list that is fast to remove from at the front) with the times of
the requests I accepted. For a new request at time `t`, I remove times `<= t - W` from the front
(they are outside the window), then accept the request if fewer than `N` times remain. Rejected
requests are not stored, so they do not count toward the limit. Every request is added once and
removed at most once, so the total time is **O(n)**.

**Across multiple servers:** the counters must be shared, so they move out of the program's memory
into something every server can use, for example Redis (one sorted set per client, a short script
so that "check and add" is one atomic step, and a TTL so idle clients disappear). Another option is
to route each client to the same server every time (by hashing `client_id`), so its counter lives
in one place.

## Task 3 - Contact Pipeline
`python pipeline.py contacts.csv` reads the file one row at a time. Each row is cleaned (spaces
trimmed, email lowercase, name in Title Case) and validated (`missing_email`, `invalid_email`,
`invalid_date`). Each row is processed inside `try/except`, so a broken row is rejected and the
program carries on. Valid rows are stored in a dictionary keyed by email. When an email appears
again, the two rows are merged: the newer row wins, but empty fields in the newer row are filled
from the older row.

Result on the sample file: 3 clean rows and 4 rejected rows (ids 2, 7, 9 and 10).

**For a 5 GB file:** the file is already read row by row, and only one merged row per email is kept
(not every row), so memory depends on the number of unique emails, not on the file size. If that is
still too big, I would split the rows into many smaller files by a hash of the email (the same email
always lands in the same file), clean each small file on its own, and combine the results. Another
option is to load everything into a database (SQLite or DuckDB) with `email` as the key. I would
also write the output as I go instead of at the end.

## Task 4 - Webhook Ingestion Service
FastAPI + SQLite. Endpoints: `POST /events`, `GET /events/{id}`, `GET /stats`, and the bonus
`GET /events/failed/summary`.

```bash
cd task4/app
uvicorn main:app --port 8000
```

Send an event (PowerShell):
```powershell
$body = '{"id":"evt_123","type":"lead.created","payload":{"name":"Ada"}}'
Invoke-RestMethod -Method Post -Uri http://localhost:8000/events -ContentType "application/json" -Body $body
```
Send an event (macOS / Linux):
```bash
curl -X POST localhost:8000/events -H "content-type: application/json" \
  -d '{"id":"evt_123","type":"lead.created","payload":{"name":"Ada"}}'
```
Send the same command again and the answer says `"duplicate": true`. Then check
`http://localhost:8000/events/evt_123` and `http://localhost:8000/stats`.

How it works:
- **Validation:** a Pydantic model checks the body. A bad body gets a clear `422` error.
- **Idempotency:** `id` is the table's PRIMARY KEY and the insert is `INSERT OR IGNORE`. The
  database decides, in one step, which request came first, so two identical requests at the same
  moment still create only one row (there is a test with 20 threads at once). New events get
  `202`, duplicates get `200` with `"duplicate": true`.
- **Fast POST:** the request only writes to the database. A background thread does the forwarding.
- **Forwarding:** events are sent to `https://httpbin.org/status/200,500,503`.
- **Retries:** after a failure the worker waits about 1s, 2s, 4s, 8s (max 60s) with random jitter.
  After 5 attempts the event is marked `failed`. `attempts` and `last_error` are stored.
- **Restart:** events live in SQLite, so anything still `pending` is picked up again at startup.
- **Bonus:** the summary endpoint uses Google Gemini (free tier). It needs the `GEMINI_API_KEY`
  environment variable. The key is never stored in the repo.

**3 things I would change before running this in production:**
1. Use PostgreSQL (or a real queue such as SQS or Redis) instead of SQLite, and run the workers as
   a separate process, so several servers and workers can share the work safely.
2. Sign the outgoing requests and send the event id as an idempotency key (delivery can happen
   twice), add a way to replay `failed` events, and stop hammering a destination that is down.
3. Add authentication for senders, limits on body size and request rate, plus logging, metrics and
   alerts (queue size, failure rate).