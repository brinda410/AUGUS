"""Daily words: five new words a day, practised in the learner's own sentences.

- The word bank (`words.json`) holds 100 words and phrases that are useful in IELTS Speaking,
  each with a definition, collocations and two example sentences, written for AUGUS.
- Each day the learner gets five words they have not seen yet, from B1 up to C1.
- A word counts as learnt once the learner writes a sentence of their own that uses it
  (any inflected form) and is not a copy of an example. A learnt word becomes an FSRS
  review card, so it comes back before it is forgotten.
- Any other word can be looked up in the dictionary (Free Dictionary API, cached).
"""

import json
import logging
import random
import re
from functools import lru_cache
from pathlib import Path

import httpx

from ..analysis.text import tokens

log = logging.getLogger(__name__)

DAILY_COUNT = 5
LEVEL_ORDER = {"A2": 0, "B1": 1, "B2": 2, "C1": 3}
MIN_SENTENCE_WORDS = 6


@lru_cache
def bank() -> dict[str, dict]:
    data = json.loads(Path(__file__).with_name("words.json").read_text(encoding="utf-8"))
    return {d["word"]: d for d in data}


def pick_daily(seen: set[str], seed: str, count: int = DAILY_COUNT) -> list[str]:
    """Unseen words, easiest level first, shuffled within a level so learners differ."""
    rng = random.Random(seed)
    fresh = [w for w in bank() if w not in seen]
    rng.shuffle(fresh)
    fresh.sort(key=lambda w: LEVEL_ORDER.get(bank()[w]["level"], 9))
    return fresh[:count]


def _forms(word: str) -> set[str]:
    """Inflected forms of one word: plural/3rd person, past, -ing, comparative."""
    w = word.lower()
    forms = {w, w + "s", w + "es", w + "ed", w + "d", w + "ing", w + "er", w + "est", w + "ly"}
    if w.endswith("e"):
        forms |= {w[:-1] + "ing", w[:-1] + "ed"}
    if w.endswith("y"):
        forms |= {w[:-1] + "ies", w[:-1] + "ied", w[:-1] + "ily"}
    if len(w) >= 3 and w[-1] not in "aeiouwy" and w[-2] in "aeiou" and w[-3] not in "aeiou":
        forms |= {w + w[-1] + "ed", w + w[-1] + "ing"}
    irregular = {"get": {"got", "gotten", "getting"}, "go": {"went", "gone", "goes"}, "take": {"took", "taken"}, "keep": {"kept"}}
    return forms | irregular.get(w, set())


def uses_word(sentence: str, word: str) -> bool:
    """True if the sentence contains the word or phrase, allowing inflection of each part."""
    sent = tokens(sentence.replace("-", " "))
    parts = tokens(word.replace("-", " ").replace("your", ""))
    if not parts:
        return False
    options = [_forms(p) if len(p) > 2 else {p} for p in parts]
    # phrase words must appear in order, allowing up to two words between them ("rely heavily on")
    for start, tok in enumerate(sent):
        if tok not in options[0]:
            continue
        pos, ok = start, True
        for opt in options[1:]:
            window = sent[pos + 1 : pos + 4]
            hit = next((k for k, t in enumerate(window) if t in opt), None)
            if hit is None:
                ok = False
                break
            pos = pos + 1 + hit
        if ok:
            return True
    return False


def check_sentence(entry: dict, sentence: str) -> dict:
    words = tokens(sentence)
    problems = []
    if not uses_word(sentence, entry["word"]):
        problems.append(f"Use “{entry['word']}” (or a form of it, like “{entry['word']}s” or “{entry['word']}ed”) in your sentence.")
    if len(words) < MIN_SENTENCE_WORDS:
        problems.append(f"Write a full sentence of at least {MIN_SENTENCE_WORDS} words, ideally about your own life.")
    norm = " ".join(words)
    if any(" ".join(tokens(ex)) == norm for ex in entry["examples"]):
        problems.append("That is the example sentence. Write your own, about something true for you.")
    used_collocation = next((c for c in entry.get("collocations", []) if uses_word(sentence, c)), None)
    return {
        "ok": not problems,
        "problems": problems,
        "collocation": used_collocation,
        "praise": (f"Great: you used the collocation “{used_collocation}”." if used_collocation else "Nice sentence.") if not problems else None,
    }


_DICT_URL = "https://api.dictionaryapi.dev/api/v2/entries/en/{}"
_WORD_RE = re.compile(r"^[a-zA-Z][a-zA-Z' -]{0,40}$")


@lru_cache(maxsize=512)
def lookup(term: str) -> dict | None:
    """Word-bank entry if we have one, otherwise the Free Dictionary API (no key needed)."""
    term = term.strip().lower()
    if not _WORD_RE.match(term):
        return None
    if term in bank():
        return {"source": "augus", **bank()[term]}
    try:
        res = httpx.get(_DICT_URL.format(term.replace(" ", "%20")), timeout=6.0)
    except httpx.HTTPError as exc:
        log.warning("Dictionary lookup failed: %s", type(exc).__name__)
        return None
    if res.status_code != 200:
        return None
    data = res.json()[0]
    meanings = []
    for m in data.get("meanings", [])[:3]:
        for d in m.get("definitions", [])[:2]:
            meanings.append({"pos": m.get("partOfSpeech", ""), "definition": d.get("definition", ""), "example": d.get("example")})
    phonetic = data.get("phonetic") or next((p.get("text") for p in data.get("phonetics", []) if p.get("text")), None)
    return {"source": "dictionaryapi.dev", "word": data.get("word", term), "phonetic": phonetic, "meanings": meanings}
