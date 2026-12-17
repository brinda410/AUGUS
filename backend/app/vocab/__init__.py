"""Daily words: five new words a day, practised in the learner's own sentences.

- The word bank (`words.json`) holds 100 words and phrases that are useful in IELTS Speaking,
  each with a definition, collocations and two example sentences, written for AUGUS.
- Each day the learner gets five words they have not seen yet, from B1 up to C1.
- A word counts as learnt once the learner writes a sentence of their own that uses it
  (any inflected form) and is not a copy of an example. A learnt word becomes an FSRS
  review card, so it comes back before it is forgotten.
- When the bank runs out the words never stop: Gemini writes new ones at the learner's level
  (checked: real word, unseen, examples that use it); without a key, a further list of IELTS words
  is filled in from the dictionary. New words are stored once and shared by all learners.
- The level adapts to the learner: it rises as words are learnt and holds while they need
  many tries to use words correctly.
- Any other word can be looked up in the dictionary (Free Dictionary API, cached), with its
  British pronunciation (UK IPA and a UK recording when one exists; the browser plays it from the
  dictionary's own media host, the only third-party source the page's CSP allows).
"""

import json
import logging
import random
import re
from functools import lru_cache
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

from .. import llm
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
    if any(" ".join(tokens(ex)) == norm for ex in entry.get("examples", [])):
        problems.append("That is the example sentence. Write your own, about something true for you.")
    used_collocation = next((c for c in entry.get("collocations", []) if uses_word(sentence, c)), None)
    return {
        "ok": not problems,
        "problems": problems,
        "collocation": used_collocation,
        "praise": (f"Great: you used the collocation “{used_collocation}”." if used_collocation else "Nice sentence.") if not problems else None,
    }


_DICT_URL = "https://api.dictionaryapi.dev/api/v2/entries/en/{}"
_AUDIO_PREFIX = "https://api.dictionaryapi.dev/media/pronunciations/"
_WORD_RE = re.compile(r"^[a-zA-Z][a-zA-Z' -]{0,40}$")


@lru_cache(maxsize=1024)
def _dictionary(term: str) -> list | None:
    try:
        res = httpx.get(_DICT_URL.format(term.replace(" ", "%20")), timeout=6.0)
    except httpx.HTTPError as exc:
        log.warning("Dictionary lookup failed: %s", type(exc).__name__)
        return None
    return res.json() if res.status_code == 200 else None


def _uk_pronunciation(data: list) -> tuple[str | None, str | None]:
    """(UK IPA, UK recording URL). Prefers phonetics whose recording is the British one."""
    phonetics = [p for entry in data for p in entry.get("phonetics", [])]
    uk = next((p for p in phonetics if str(p.get("audio", "")).endswith("-uk.mp3")), None)
    ipa = (uk or {}).get("text") or next((p.get("text") for p in phonetics if p.get("text")), None) or data[0].get("phonetic")
    audio = uk.get("audio") if uk and str(uk.get("audio", "")).startswith(_AUDIO_PREFIX) else None
    return ipa, audio


def lookup(term: str, known: dict | None = None) -> dict | None:
    """Any English word: meanings and examples, British IPA and whether a UK recording exists.

    `known` is AUGUS's own entry for the word (bank or generated), shown first when present.
    """
    term = term.strip().lower()
    if not _WORD_RE.match(term):
        return None
    known = known or bank().get(term)
    data = _dictionary(term)
    if not data and not known:
        return None
    ipa = audio = None
    meanings = []
    if data:
        ipa, audio = _uk_pronunciation(data)
        for entry in data[:2]:
            for m in entry.get("meanings", [])[:3]:
                for d in m.get("definitions", [])[:2]:
                    meanings.append({"pos": m.get("partOfSpeech", ""), "definition": d.get("definition", ""), "example": d.get("example")})
    out = {"word": term, "phonetic": ipa, "ipa_uk": ipa, "has_uk_audio": bool(audio), "audio_uk": audio, "meanings": meanings[:6],
           "source": "augus" if known else "dictionaryapi.dev"}
    if known:
        out = {**known, **out, "ipa_uk": known.get("ipa_uk") or ipa}
    return out


# ------------------------------------------------------------------ words beyond the bank

LEVELS = ["B1", "B2", "C1"]


def target_level(learnt: int, mean_attempts: float) -> str:
    """Rise a level every 40 learnt words; stay a level lower while words take many tries."""
    idx = min(learnt // 40, 2)
    if mean_attempts > 2.5:
        idx = max(idx - 1, 0)
    return LEVELS[idx]


@lru_cache
def more_words() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in Path(__file__).with_name("more_words.txt").read_text(encoding="utf-8").splitlines():
        if ":" in line and not line.startswith("#"):
            level, words = line.split(":", 1)
            out[level.strip()] = [w.strip() for w in words.split(",") if w.strip()]
    return out


class _NewWord(BaseModel):
    word: str = Field(max_length=40)
    pos: str = Field(max_length=30)
    definition: str = Field(max_length=200)
    collocations: list[str] = Field(max_length=4)
    examples: list[str] = Field(max_length=3)
    ipa_uk: str = Field(max_length=60)


class _NewWords(BaseModel):
    words: list[_NewWord]


def valid_new_word(w: dict, taken: set[str]) -> bool:
    word = w["word"].strip().lower()
    return (
        bool(_WORD_RE.match(word)) and len(word.split()) <= 3 and word not in taken
        and 5 <= len(w["definition"]) <= 200
        and len(w["examples"]) >= 2 and all(uses_word(e, word) for e in w["examples"])
    )


def write_words(level: str, taken: set[str], count: int) -> list[dict]:
    """New words from Gemini, checked; [] without a key or when nothing passes."""
    avoid = ", ".join(sorted(taken)[-300:])
    prompt = f"""Suggest {count + 3} useful English words or short phrases for an IELTS Speaking candidate at CEFR {level}.
Choose words a learner can use when talking about everyday life, work, study, places, people, technology and society.
Do not use any of these words: {avoid}.
For each: "word" (lower case), "pos", "definition" (one clear line), "collocations" (two or three natural British collocations),
"examples" (two natural spoken sentences that each use the word, about real life), "ipa_uk" (British Received Pronunciation IPA between slashes).
{llm.BRITISH_STYLE}"""
    out = llm.generate(prompt, _NewWords)
    if not out:
        return []
    good, seen = [], set(taken)
    for w in out.words:
        d = {**w.model_dump(), "word": w.word.strip().lower(), "level": level, "source": "gemini"}
        if valid_new_word(d, seen):
            good.append(d)
            seen.add(d["word"])
    return good[:count]


def dictionary_words(level: str, taken: set[str], count: int) -> list[dict]:
    """Words from the further list, filled in from the dictionary (needs the network, not a key)."""
    out = []
    order = LEVELS[LEVELS.index(level):] + LEVELS[: LEVELS.index(level)]
    for lv in order:
        for word in more_words().get(lv, []):
            if len(out) >= count:
                return out
            if word in taken:
                continue
            data = _dictionary(word)
            if not data:
                continue
            ipa, _ = _uk_pronunciation(data)
            defs = [(m.get("partOfSpeech", ""), d) for e in data for m in e.get("meanings", []) for d in m.get("definitions", [])]
            if not defs:
                continue
            examples = [d["example"] for _, d in defs if d.get("example") and uses_word(d["example"], word)][:2]
            out.append({"word": word, "level": lv, "pos": defs[0][0], "definition": defs[0][1].get("definition", "")[:200],
                        "collocations": [], "examples": examples, "ipa_uk": ipa or "", "source": "dictionary"})
    return out
