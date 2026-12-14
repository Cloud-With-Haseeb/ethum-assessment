"""Task 1: Rebuild the Word.

Each rule "X>Y" means X is immediately followed by Y. Every letter appears once,
so the rules must form ONE simple chain: each letter has at most one successor and
at most one predecessor, there is exactly one head (no predecessor), and walking
from the head visits every letter (otherwise there is a cycle or several words).

Time: O(n) in rules (+ O(26) for the walk). Space: O(26).
"""

IMPOSSIBLE = "IMPOSSIBLE"


def _is_upper(c: str) -> bool:
    return "A" <= c <= "Z"


def solution(rules):
    nxt = {}    # letter -> its successor
    prev = {}   # letter -> its predecessor
    letters = set()

    for rule in rules:
        if not isinstance(rule, str):
            return IMPOSSIBLE
        rule = rule.strip()
        if len(rule) != 3 or rule[1] != ">" or not (_is_upper(rule[0]) and _is_upper(rule[2])):
            return IMPOSSIBLE  # malformed rule
        a, b = rule[0], rule[2]
        if a == b:
            return IMPOSSIBLE  # a letter can't follow itself (each letter appears once)
        if nxt.setdefault(a, b) != b:
            return IMPOSSIBLE  # a has two different successors
        if prev.setdefault(b, a) != a:
            return IMPOSSIBLE  # b has two different predecessors
        letters.add(a)
        letters.add(b)

    if not letters:
        return IMPOSSIBLE  # no rules -> no unique word

    heads = [c for c in letters if c not in prev]
    if len(heads) != 1:
        return IMPOSSIBLE  # 0 heads = pure cycle, >1 heads = separate words

    word = []
    cur = heads[0]
    while cur is not None:
        word.append(cur)
        cur = nxt.get(cur)

    # If something is left over, it's a disconnected cycle (e.g. A>B, C>D, D>C)
    return "".join(word) if len(word) == len(letters) else IMPOSSIBLE
