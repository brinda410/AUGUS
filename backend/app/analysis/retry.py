"""'Say it again': compare a re-spoken sentence with the corrected target sentence."""

from difflib import SequenceMatcher

from .text import FILLERS, tokens

PASS_RATIO = 0.9


def compare(target: str, heard: str, must_include: str | None = None) -> dict:
    target_words = tokens(target)
    heard_words = [w for w in tokens(heard) if w not in FILLERS]
    matcher = SequenceMatcher(a=target_words, b=heard_words, autojunk=False)

    diff = []
    for op, a0, a1, b0, b1 in matcher.get_opcodes():
        if op == "equal":
            diff += [{"word": w, "status": "ok"} for w in target_words[a0:a1]]
        else:
            diff += [{"word": w, "status": "missing"} for w in target_words[a0:a1]]
            diff += [{"word": w, "status": "extra"} for w in heard_words[b0:b1]]

    ratio = matcher.ratio() if target_words else 0.0
    fix_present = True
    if must_include:
        needed = tokens(must_include)
        fix_present = any(heard_words[i : i + len(needed)] == needed for i in range(len(heard_words) - len(needed) + 1))
    return {
        "match": round(ratio, 3),
        "fix_present": fix_present,
        "passed": ratio >= PASS_RATIO and fix_present,
        "diff": diff,
    }
