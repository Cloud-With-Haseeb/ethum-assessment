from solution import solution


def test_peru():
    assert solution(["P>E", "E>R", "R>U"]) == "PERU"


def test_spain_notes_in_mixed_order():
    assert solution(["I>N", "A>I", "P>A", "S>P"]) == "SPAIN"


def test_hungary():
    assert solution(["U>N", "G>A", "R>Y", "H>U", "N>G", "A>R"]) == "HUNGARY"


def test_cycle_is_impossible():
    assert solution(["A>B", "B>A"]) == "IMPOSSIBLE"


def test_two_letters_after_same_letter():
    assert solution(["A>B", "A>C"]) == "IMPOSSIBLE"


def test_two_letters_before_same_letter():
    assert solution(["A>C", "B>C"]) == "IMPOSSIBLE"


def test_two_separate_words():
    assert solution(["A>B", "C>D"]) == "IMPOSSIBLE"


def test_duplicate_rules_are_fine():
    assert solution(["A>B", "A>B"]) == "AB"


def test_line_plus_separate_circle():
    assert solution(["A>B", "C>D", "D>C"]) == "IMPOSSIBLE"


def test_letter_after_itself():
    assert solution(["A>A"]) == "IMPOSSIBLE"


def test_no_rules():
    assert solution([]) == "IMPOSSIBLE"


def test_badly_written_rule():
    assert solution(["AB"]) == "IMPOSSIBLE"
    assert solution(["A->B"]) == "IMPOSSIBLE"


def test_10000_rules_all_26_letters():
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    rules = []
    for i in range(25):
        rules.append(letters[i] + ">" + letters[i + 1])
    rules = rules * 400   # 25 * 400 = 10,000 rules
    assert solution(rules) == letters