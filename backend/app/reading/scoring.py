"""Score a read-aloud recording against its passage.

1. Normalise both texts the same way (case, punctuation, digits to words, one spelling for British and
   American variants), so British passages score the same whichever spelling the recogniser writes.
2. Align the recogniser's words to the passage with a weighted edit distance. Every passage word
   ends up correct, misread (the recogniser heard a different word) or skipped. Extra words
   are split into fillers, repetitions (self-corrections) and other insertions.
3. Measure from the word timings: words correct per minute (WCPM, the standard oral-reading
   fluency measure), pauses at punctuation (good phrasing) and pauses inside phrases.
4. Clarity from recogniser confidence on correctly read words; expression from pitch variation.

The recogniser is primed with a disfluent prompt, never with the passage, so it reports what
was said rather than what should have been said.
"""

import re
from dataclasses import dataclass

from ..analysis.fluency import Word
from ..analysis.text import FILLERS, tokens
from .passages import LEVELS, Passage

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
SPELLING = {
    "travelled": "traveled", "travelling": "traveling", "colour": "color", "colours": "colors", "favourite": "favorite",
    "neighbourhood": "neighborhood", "neighbourhoods": "neighborhoods", "recognise": "recognize", "recognises": "recognizes",
    "maximise": "maximize", "organise": "organize", "realise": "realize", "centre": "center", "centres": "centers",
    "programme": "program", "practise": "practice", "behaviour": "behavior", "theatre": "theater", "grey": "gray",
    "okay": "ok", "mum": "mom", "programmes": "programs", "jewellery": "jewelry", "tyre": "tire", "tyres": "tires",
    "cheque": "check", "aluminium": "aluminum", "storey": "story", "sceptical": "skeptical", "mould": "mold", "plough": "plow",
    "learnt": "learned", "spelt": "spelled", "dreamt": "dreamed", "burnt": "burned", "enrol": "enroll", "fulfil": "fulfill",
    "skilful": "skillful", "defence": "defense", "offence": "offense", "licence": "license", "pretence": "pretense",
    "catalogue": "catalog", "dialogue": "dialog", "dialogues": "dialogs", "analogue": "analog", "manoeuvre": "maneuver",
}
_RE_WORDS = {"centre", "theatre", "metre", "litre", "fibre", "kilometre", "centimetre", "millimetre", "spectre", "sombre", "calibre", "lustre"}
_DOUBLE_L = re.compile(r"^(travel|cancel|label|model|fuel|level|signal|counsel|marvel|quarrel|channel|tunnel|equal|dial|total|pedal)l(ed|ing|er|ers)$")


def canonical(t: str) -> str:
    """One spelling for British and American variants of a word."""
    if t in SPELLING:
        return SPELLING[t]
    if (t.rstrip("s") in _RE_WORDS):
        return t.rstrip("s")[:-2] + "er" + ("s" if t.endswith("s") else "")
    if m := _DOUBLE_L.match(t):
        return m.group(1) + m.group(2)
    if len(t) >= 6:
        t = re.sub(r"our(s|ed|ing|ite|ites|able|hood|hoods|less)?$", r"or\1", t)
        t = re.sub(r"(\w{3})is(e|es|ed|ing|ation|ations)$", r"\1iz\2", t)
        t = re.sub(r"ys(e|es|ed|ing)$", r"yz\1", t)
    return t

CLEAR_PROBABILITY = 0.6
PHRASE_PAUSE_S = 0.15  # a pause long enough to mark a phrase boundary
MID_PHRASE_PAUSE_S = 0.5  # a hesitation inside a phrase


def _number_words(n: int) -> list[str]:
    if n < 20:
        return [_ONES[n]]
    if n < 100:
        return [_TENS[n // 10]] + ([_ONES[n % 10]] if n % 10 else [])
    return [str(n)]


def normalise(text: str) -> list[str]:
    out: list[str] = []
    for raw in re.findall(r"\d+|[a-zA-Z']+", text.replace("’", "'")):
        if raw.isdigit():
            out += _number_words(int(raw))
            continue
        for t in tokens(raw):
            out.append(canonical(t))
    return out


@dataclass
class _Hyp:
    norm: str
    word: Word


def _hyp_tokens(words: list[Word]) -> list[_Hyp]:
    out = []
    for w in words:
        for t in normalise(w.text):
            out.append(_Hyp(t, w))
    return out


def _similar(a: str, b: str) -> bool:
    """Close spellings (likely a mispronunciation of the same word) are cheaper to substitute."""
    if a[:3] == b[:3] or a[-3:] == b[-3:]:
        return True
    return False


def align(ref: list[str], hyp: list[str]) -> list[tuple[str, int | None, int | None]]:
    """Weighted Levenshtein alignment. Returns ops: ('ok'|'sub'|'del'|'ins', ref index, hyp index)."""
    n, m = len(ref), len(hyp)
    INS, DEL = 1.0, 1.0
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = i * DEL
    for j in range(1, m + 1):
        dp[0][j] = j * (0.5 if hyp[j - 1] in FILLERS else INS)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            ins_cost = 0.5 if hyp[j - 1] in FILLERS else INS
            if ref[i - 1] == hyp[j - 1]:
                sub = dp[i - 1][j - 1]
            else:
                sub = dp[i - 1][j - 1] + (1.2 if _similar(ref[i - 1], hyp[j - 1]) else 1.6)
            dp[i][j] = min(sub, dp[i - 1][j] + DEL, dp[i][j - 1] + ins_cost)
    ops = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            same = ref[i - 1] == hyp[j - 1]
            cost = 0.0 if same else (1.2 if _similar(ref[i - 1], hyp[j - 1]) else 1.6)
            if abs(dp[i][j] - (dp[i - 1][j - 1] + cost)) < 1e-9:
                ops.append(("ok" if same else "sub", i - 1, j - 1))
                i, j = i - 1, j - 1
                continue
        if i > 0 and abs(dp[i][j] - (dp[i - 1][j] + DEL)) < 1e-9:
            ops.append(("del", i - 1, None))
            i -= 1
            continue
        ops.append(("ins", None, j - 1))
        j -= 1
    ops.reverse()
    return _merge_compounds(ops, ref, hyp)


def _merge_compounds(ops: list, ref: list[str], hyp: list[str]) -> list:
    """'every day' read as 'everyday' (or the reverse) is not an error."""
    out = []
    k = 0
    while k < len(ops):
        op = ops[k]
        nxt = ops[k + 1] if k + 1 < len(ops) else None
        if nxt and op[0] in ("del", "ins") and nxt[0] == "sub":
            r, h = nxt[1], nxt[2]
            if op[0] == "del" and ref[op[1]] + ref[r] == hyp[h]:
                out += [("ok", op[1], h), ("ok", r, h)]
                k += 2
                continue
            if op[0] == "ins" and hyp[op[2]] + hyp[h] == ref[r]:
                out += [("ok", r, h)]
                k += 2
                continue
        if op[0] == "sub" and nxt:
            r, h = op[1], op[2]
            if nxt[0] == "del" and ref[r] + ref[nxt[1]] == hyp[h]:
                out += [("ok", r, h), ("ok", nxt[1], h)]
                k += 2
                continue
            if nxt[0] == "ins" and hyp[h] + hyp[nxt[2]] == ref[r]:
                out += [("ok", r, h)]
                k += 2
                continue
        out.append(op)
        k += 1
    return out


# Word accuracy -> score, following the usual oral-reading bands: 98%+ independent,
# 95-97% instructional, below 90% frustration level.
ACCURACY_POINTS = [(0.70, 0.0), (0.80, 30.0), (0.90, 65.0), (0.95, 85.0), (0.98, 95.0), (1.0, 100.0)]


def _accuracy_score(accuracy: float) -> float:
    if accuracy <= ACCURACY_POINTS[0][0]:
        return 0.0
    for (x0, y0), (x1, y1) in zip(ACCURACY_POINTS, ACCURACY_POINTS[1:]):
        if accuracy <= x1:
            return y0 + (y1 - y0) * (accuracy - x0) / (x1 - x0)
    return 100.0


def _score_band(value: float, good_low: float, good_high: float, zero_low: float, zero_high: float) -> float:
    """100 inside [good_low, good_high], falling linearly to 0 at zero_low / zero_high."""
    if good_low <= value <= good_high:
        return 100.0
    if value < good_low:
        return max(0.0, 100 * (value - zero_low) / (good_low - zero_low))
    return max(0.0, 100 * (zero_high - value) / (zero_high - good_high))


def score_reading(passage: Passage, words: list[Word], prosody: dict | None = None) -> dict:
    display = passage.text.split()
    # map each normalised reference token back to the display word it came from
    ref: list[str] = []
    ref_display: list[int] = []
    for d, w in enumerate(display):
        for t in normalise(w):
            ref.append(t)
            ref_display.append(d)
    hyp = _hyp_tokens(words)
    ops = align(ref, [h.norm for h in hyp])

    status = ["skipped"] * len(ref)
    heard: list[str | None] = [None] * len(ref)
    prob: list[float | None] = [None] * len(ref)
    timing: list[tuple[float, float] | None] = [None] * len(ref)
    fillers = repetitions = insertions = 0
    last_ref = -1
    for op, r, h in ops:
        if op in ("ok", "sub"):
            status[r] = "correct" if op == "ok" else "misread"
            heard[r] = hyp[h].word.text.strip(" ,.?!;:") if op == "sub" else None
            prob[r] = hyp[h].word.probability
            timing[r] = (hyp[h].word.start, hyp[h].word.end)
            last_ref = r
        elif op == "del":
            last_ref = r
        else:
            t = hyp[h].norm
            if t in FILLERS:
                fillers += 1
            elif t in ref[max(0, last_ref - 3) : last_ref + 2]:
                repetitions += 1  # re-reading nearby words: a self-correction
            else:
                insertions += 1

    # unclear: read correctly but with low recogniser confidence
    for i, s in enumerate(status):
        if s == "correct" and prob[i] is not None and prob[i] < CLEAR_PROBABILITY:
            status[i] = "unclear"

    n = len(ref)
    correct = sum(s in ("correct", "unclear") for s in status)
    accuracy = correct / n if n else 0.0
    spoken = [t for t in timing if t]
    reading_time = (spoken[-1][1] - spoken[0][0]) if len(spoken) >= 2 else 0.0
    wcpm = correct / (reading_time / 60) if reading_time > 1 else 0.0
    completion = (max(i for i, t in enumerate(timing) if t) + 1) / n if spoken else 0.0

    # phrasing: pauses between consecutive read words, at punctuation vs inside phrases
    punct_total = punct_paused = mid_pauses = 0
    hesitations: list[str] = []
    for i in range(n - 1):
        if timing[i] is None or timing[i + 1] is None:
            continue
        gap = timing[i + 1][0] - timing[i][1]
        at_punct = ref_display[i] != ref_display[i + 1] and display[ref_display[i]][-1] in ",.;:?!"
        if at_punct:
            punct_total += 1
            punct_paused += gap >= PHRASE_PAUSE_S
        elif gap >= MID_PHRASE_PAUSE_S:
            mid_pauses += 1
            hesitations.append(f"{display[ref_display[i]].strip(',.;:?!')} … {display[ref_display[i + 1]].strip(',.;:?!')}")
    phrase_share = punct_paused / punct_total if punct_total else 1.0

    target = LEVELS[passage.level]["target_wpm"]
    clear = sum(s == "correct" for s in status)
    pitch_var = (prosody or {}).get("pitch_variation_st") or 0.0
    scores = {
        "accuracy": round(_accuracy_score(accuracy)),
        "pace": round(_score_band(wcpm, target * 0.85, target * 1.3, target * 0.35, target * 2.0)) if wcpm else 0,
        "phrasing": round(max(0.0, 100 * phrase_share - 12 * mid_pauses)),
        "clarity": round(100 * clear / correct) if correct else 0,
        "expression": round(_score_band(pitch_var, 3.0, 9.0, 0.5, 14.0)) if pitch_var else None,
    }
    weights = {"accuracy": 0.45, "pace": 0.15, "phrasing": 0.15, "clarity": 0.15, "expression": 0.10}
    used = {k: w for k, w in weights.items() if scores[k] is not None}
    overall = round(sum(scores[k] * w for k, w in used.items()) / sum(used.values())) if completion > 0.3 else round(_accuracy_score(accuracy))

    # per display word, for the highlighted passage in the report
    word_status = []
    for d, w in enumerate(display):
        idx = [i for i, x in enumerate(ref_display) if x == d]
        worst = "correct"
        for i in idx:
            if status[i] == "skipped" or (status[i] == "misread" and worst != "skipped") or (status[i] == "unclear" and worst == "correct"):
                worst = status[i]
        heard_word = next((heard[i] for i in idx if heard[i]), None)
        start = next((timing[i][0] for i in idx if timing[i]), None)
        word_status.append({"text": w, "status": worst, "heard": heard_word, "start": start})

    misread = [{"word": ws["text"].strip(",.;:?!"), "heard": ws["heard"]} for ws in word_status if ws["status"] == "misread"]
    skipped = [ws["text"].strip(",.;:?!") for ws in word_status if ws["status"] == "skipped"]
    unclear = [ws["text"].strip(",.;:?!") for ws in word_status if ws["status"] == "unclear"]

    result = {
        "overall": overall,
        "scores": scores,
        "accuracy": round(accuracy, 3),
        "wcpm": round(wcpm, 1),
        "target_wpm": target,
        "completion": round(completion, 3),
        "reading_time_s": round(reading_time, 1),
        "counts": {
            "words": n, "correct": clear, "unclear": len(unclear), "misread": len(misread), "skipped": len(skipped),
            "fillers": fillers, "repetitions": repetitions, "insertions": insertions, "mid_phrase_pauses": mid_pauses,
        },
        "punctuation_pause_share": round(phrase_share, 3),
        "pitch_variation_st": round(pitch_var, 2),
        "misread": misread,
        "skipped": skipped,
        "unclear": unclear,
        "hesitations": hesitations[:6],
        "words": word_status,
    }
    result["verdict"], result["suggestions"] = _advice(passage, result)
    return result


def _advice(passage: Passage, r: dict) -> tuple[str, list[dict]]:
    tips: list[dict] = []
    c, s = r["counts"], r["scores"]
    if r["completion"] < 0.9:
        tips.append({"area": "accuracy", "tip": f"You stopped after about {round(r['completion'] * 100)}% of the passage. Read it to the end, even slowly; finishing matters more than speed."})
    if r["misread"]:
        pairs = ", ".join(f"“{m['word']}” (heard “{m['heard']}”)" for m in r["misread"][:4])
        tips.append({"area": "accuracy", "tip": f"Check these words: {pairs}. Say each one slowly three times, then read its sentence again."})
    if c["skipped"] >= 2:
        tips.append({"area": "accuracy", "tip": f"You skipped {c['skipped']} words, for example “{r['skipped'][0]}”. Small words count: follow the line with your finger or the cursor."})
    if r["unclear"]:
        tips.append({"area": "clarity", "tip": "These words were hard to recognise: " + ", ".join(f"“{w}”" for w in r["unclear"][:5]) + ". Open your mouth more and finish the last sound of each word."})
    target = r["target_wpm"]
    if r["wcpm"] and r["wcpm"] < target * 0.85:
        tips.append({"area": "pace", "tip": f"You read {r['wcpm']:.0f} correct words per minute; aim for about {target} at this level. Read the passage once silently first, then aloud in phrases rather than word by word."})
    elif r["wcpm"] > target * 1.3:
        tips.append({"area": "pace", "tip": f"At {r['wcpm']:.0f} words per minute you are rushing. Slow down a little and let each full stop breathe."})
    if r["hesitations"]:
        tips.append({"area": "phrasing", "tip": "You paused inside phrases at: " + "; ".join(r["hesitations"][:3]) + ". Read those groups as one unit."})
    if r["punctuation_pause_share"] < 0.6:
        tips.append({"area": "phrasing", "tip": "Pause briefly at commas and full stops. It helps the listener and gives you time to breathe."})
    if s.get("expression") is not None and s["expression"] < 70:
        tips.append({"area": "expression", "tip": "Your voice stayed quite flat. Let your pitch rise on new or important words and fall at the end of statements."})
    if c["fillers"] >= 2:
        tips.append({"area": "pace", "tip": f"You said “um” or “uh” {c['fillers']} times. When you lose your place, pause silently instead."})
    tips.append({"area": "focus", "tip": f"This passage practises: {passage.focus.lower()}."})

    overall = r["overall"]
    if overall >= 90 and r["accuracy"] >= 0.95:
        verdict = "Excellent. You are ready for the next level."
    elif overall >= 75:
        verdict = "Good reading. Polish the points below, then try again or move up."
    elif overall >= 55:
        verdict = "Getting there. Practise this passage once more, focusing on the first tip."
    else:
        verdict = "This level is challenging for now. Try an easier passage, then come back."
    return verdict, tips
