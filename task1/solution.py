# Task 1: Rebuild the Word
#
# Each rule such as "P>E" means: the letter P comes immediately before E.
# Approach: read all the rules, find the first letter of the word,
# then follow the chain of letters from there to rebuild the word.

def solution(rules):
    next_letter = {}       # maps a letter to the letter that comes right after it
    previous_letter = {}   # maps a letter to the letter that comes right before it
    all_letters = set()    # every distinct letter found in the rules

    # STEP 1: read every rule and check it for contradictions
    for rule in rules:
        # a valid rule has exactly 3 characters, with ">" in the middle
        if len(rule) != 3 or rule[1] != ">":
            return "IMPOSSIBLE"

        first = rule[0]    # the letter that comes first
        second = rule[2]   # the letter that comes right after it

        # "first" already has a different letter after it (e.g. A>B and A>C)
        if first in next_letter and next_letter[first] != second:
            return "IMPOSSIBLE"

        # "second" already has a different letter before it (e.g. A>C and B>C)
        if second in previous_letter and previous_letter[second] != first:
            return "IMPOSSIBLE"

        # the rule is consistent, so store it
        next_letter[first] = second
        previous_letter[second] = first
        all_letters.add(first)
        all_letters.add(second)

    # STEP 2: find the first letter of the word (the one with no letter before it)
    start_letters = []
    for letter in all_letters:
        if letter not in previous_letter:
            start_letters.append(letter)

    # there must be exactly one start letter
    # (none = the rules form a cycle, more than one = several separate words)
    if len(start_letters) != 1:
        return "IMPOSSIBLE"

    # STEP 3: start at the first letter and follow the chain to build the word
    word = ""
    current = start_letters[0]
    while True:
        word = word + current                  # add this letter to the word
        if current not in next_letter:
            break                              # no letter after it: the word is complete
        current = next_letter[current]         # move on to the next letter

    # STEP 4: the word must contain every letter from the rules
    if len(word) != len(all_letters):
        return "IMPOSSIBLE"                    # some letters belong to a separate chain

    return word