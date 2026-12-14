import time
from rate_limiter import rejected, rejected_per_client


def test_example_a1():
    assert rejected([1, 1, 1, 2, 3, 4, 5, 6], N=3, W=3) == [3, 4]


def test_example_a2():
    assert rejected([10, 11, 12, 13, 14, 20], N=2, W=5) == [2, 3, 4]


def test_example_b():
    requests = [("a", 1), ("b", 1), ("a", 2), ("a", 3), ("b", 3), ("a", 7)]
    assert rejected_per_client(requests, N=2, W=5) == [3]


def test_empty_list():
    assert rejected([], 3, 3) == []
    assert rejected_per_client([], 3, 3) == []


def test_window_edge():
    # window is (t-W, t]. At t=4, W=3 the request at time 1 is already out.
    assert rejected([1, 4], N=1, W=3) == []
    # At t=3, W=3 the request at time 1 is still inside.
    assert rejected([1, 3], N=1, W=3) == [1]


def test_rejected_requests_do_not_count():
    assert rejected([1, 2, 3, 6], N=1, W=5) == [1, 2]


def test_limit_zero_rejects_everything():
    assert rejected([1, 2, 3], N=0, W=5) == [0, 1, 2]


def test_many_at_same_time():
    assert rejected([5, 5, 5, 5, 5, 5], N=2, W=1) == [2, 3, 4, 5]


def test_clients_do_not_affect_each_other():
    requests = [("a", 1), ("a", 1), ("b", 1), ("b", 1), ("a", 1)]
    assert rejected_per_client(requests, N=2, W=10) == [4]


def test_100000_requests_is_fast():
    requests = []
    for i in range(100000):
        requests.append(("client" + str(i % 10000), i // 10))
    start = time.time()
    rejected_per_client(requests, N=3, W=50)
    assert time.time() - start < 2