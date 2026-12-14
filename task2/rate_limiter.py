# Task 2: API Rate Limiter
#
# A request at time t is accepted if fewer than N accepted requests
# happened in the window (t - W, t]. Otherwise it is rejected.
# Rejected requests are NOT remembered, so they never count toward the limit.
#
# For each client we keep a deque of the times of their accepted requests.
# A deque is a list that is fast to remove from at the front.
# Requests arrive in time order, so the oldest times are always at the front.

from collections import deque


def is_allowed(accepted_times, t, N, W):
    # 1) remove old requests: any time <= t - W is outside the window
    while len(accepted_times) > 0 and accepted_times[0] <= t - W:
        accepted_times.popleft()

    # 2) if the window still has room, accept the request and remember its time
    if len(accepted_times) < N:
        accepted_times.append(t)
        return True

    # 3) the window is full: reject the request (and do not remember it)
    return False


# Part A: one stream of requests
def rejected(timestamps, N, W):
    accepted_times = deque()
    rejected_indexes = []

    for index in range(len(timestamps)):
        t = timestamps[index]
        if not is_allowed(accepted_times, t, N, W):
            rejected_indexes.append(index)

    return rejected_indexes


# Part B: every client has their own limit
def rejected_per_client(requests, N, W):
    times_by_client = {}   # maps client_id to that client's accepted times
    rejected_indexes = []

    for index in range(len(requests)):
        client_id = requests[index][0]
        t = requests[index][1]

        # first time we see this client: create an empty deque for them
        if client_id not in times_by_client:
            times_by_client[client_id] = deque()

        if not is_allowed(times_by_client[client_id], t, N, W):
            rejected_indexes.append(index)

    return rejected_indexes