"""Task 2: Sliding-window API rate limiter.

A request at time t is accepted if fewer than N *accepted* requests lie in (t-W, t].
Rejected requests are never stored, so they don't count toward the limit.

Per client we keep a deque of accepted timestamps. Timestamps arrive sorted, so the
oldest are always at the left: evict while dq[0] <= t - W. Each timestamp is appended
once and popped at most once -> O(n) total (amortised O(1) per request).
"""
from collections import deque


def _allow(dq: deque, t, N, W) -> bool:
    cutoff = t - W
    while dq and dq[0] <= cutoff:  # outside the window (t-W, t]
        dq.popleft()
    if len(dq) < N:
        dq.append(t)
        return True
    return False


def rejected(timestamps, N, W):
    dq = deque()
    return [i for i, t in enumerate(timestamps) if not _allow(dq, t, N, W)]


def rejected_per_client(requests, N, W):
    windows = {}  # client_id -> deque of accepted timestamps
    out = []
    for i, (client, t) in enumerate(requests):
        dq = windows.get(client)
        if dq is None:
            dq = windows[client] = deque()
        if not _allow(dq, t, N, W):
            out.append(i)
    return out
