from rate_limiter import rejected, rejected_per_client


def test_example_a1():
    assert rejected([1, 1, 1, 2, 3, 4, 5, 6], N=3, W=3) == [3, 4]


def test_example_a2():
    assert rejected([10, 11, 12, 13, 14, 20], N=2, W=5) == [2, 3, 4]


def test_example_b():
    reqs = [("a", 1), ("b", 1), ("a", 2), ("a", 3), ("b", 3), ("a", 7)]
    assert rejected_per_client(reqs, N=2, W=5) == [3]


def test_empty():
    assert rejected([], 3, 3) == []
    assert rejected_per_client([], 3, 3) == []


def test_window_is_half_open():
    # t=4 with W=3 -> window (1,4]; the request at t=1 is OUT, so t=4 is accepted
    assert rejected([1, 4], N=1, W=3) == []
    # t=3 with W=3 -> window (0,3]; t=1 is IN, so t=3 is rejected
    assert rejected([1, 3], N=1, W=3) == [1]


def test_rejected_requests_do_not_count():
    # 1 accepted; 2,3 rejected (not stored); at t=6 window (1,6] is empty -> accepted
    assert rejected([1, 2, 3, 6], N=1, W=5) == [1, 2]


def test_n_zero_rejects_everything():
    assert rejected([1, 2, 3], N=0, W=5) == [0, 1, 2]


def test_same_timestamp_burst():
    assert rejected([5] * 6, N=2, W=1) == [2, 3, 4, 5]


def test_clients_are_independent():
    reqs = [("a", 1), ("a", 1), ("b", 1), ("b", 1), ("a", 1)]
    assert rejected_per_client(reqs, N=2, W=10) == [4]


def test_large_input_is_fast():
    import time
    n = 100_000
    reqs = [(f"c{i % 10_000}", i // 10) for i in range(n)]
    start = time.time()
    rejected_per_client(reqs, N=3, W=50)
    assert time.time() - start < 2
