"""Shared text helpers."""

import re

FILLERS = {"um", "umm", "uh", "uhh", "uhm", "er", "erm", "ah", "ahh", "hmm", "mm", "mhm"}

_word_re = re.compile(r"[a-z]+(?:'[a-z]+)?")


def normalise(token: str) -> str:
    """Lower-case a token and strip punctuation around it."""
    match = _word_re.search(token.lower().replace("’", "'"))
    return match.group(0) if match else ""


def tokens(text: str) -> list[str]:
    return _word_re.findall(text.lower().replace("’", "'"))


def is_filler(token: str) -> bool:
    return normalise(token) in FILLERS


def contains_phrase(haystack: str, needle: str) -> bool:
    """True when the words of `needle` appear consecutively in `haystack` (case and punctuation ignored)."""
    hay, nee = tokens(haystack), tokens(needle)
    if not nee or len(nee) > len(hay):
        return False
    return any(hay[i : i + len(nee)] == nee for i in range(len(hay) - len(nee) + 1))
