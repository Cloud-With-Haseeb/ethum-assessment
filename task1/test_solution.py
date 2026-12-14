from solution import solution


def test_peru():
    assert solution(["P>E", "E>R", "R>U"]) == "PERU"


def test_spain_shuffled_order():
    assert solution(["I>N", "A>I", "P>A", "S>P"]) == "SPAIN"


def test_hungary():
    assert solution(["U>N", "G>A", "R>Y", "H>U", "N>G", "A>R"]) == "HUNGARY"


def test_cycle():
    assert solution(["A>B", "B>A"]) == "IMPOSSIBLE"


def test_two_successors():
    assert solution(["A>B", "A>C"]) == "IMPOSSIBLE"


def test_two_predecessors():
    assert solution(["A>C", "B>C"]) == "IMPOSSIBLE"


def test_two_separate_words():
    assert solution(["A>B", "C>D"]) == "IMPOSSIBLE"


def test_duplicates_allowed():
    assert solution(["A>B", "A>B"]) == "AB"


def test_chain_plus_disconnected_cycle():
    assert solution(["A>B", "C>D", "D>C"]) == "IMPOSSIBLE"


def test_self_loop():
    assert solution(["A>A"]) == "IMPOSSIBLE"


def test_empty_rules():
    assert solution([]) == "IMPOSSIBLE"


def test_malformed_rules():
    assert solution(["AB"]) == "IMPOSSIBLE"
    assert solution(["a>b"]) == "IMPOSSIBLE"
    assert solution(["A->B"]) == "IMPOSSIBLE"


def test_full_alphabet_and_many_duplicates():
    letters = [chr(ord("A") + i) for i in range(26)]
    rules = [f"{letters[i]}>{letters[i + 1]}" for i in range(25)] * 400  # 10,000 rules
    assert solution(rules) == "".join(letters)
