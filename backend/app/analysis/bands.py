"""Band estimates per IELTS criterion (version 1).

Each criterion combines measured features with transparent, documented weights:

- Fluency and Coherence: speech rate, mean length of run, fillers, long pauses (delivery),
  plus relevance (embedding similarity), linking-device range and cue-card coverage (coherence).
- Lexical Resource: MTLD diversity, share of less common words, word-choice issues.
- Grammatical Range and Accuracy: errors per 100 words (language check) and the range of complex
  structures detected offline. Without the language check only range is known, so the
  estimate is wider and marked low-confidence.
- Pronunciation: the LightGBM scorer trained on speechocean762 expert scores (falls back to
  the recognition-confidence proxy when no model file is present), adjusted for monotone intonation.

Output is a half-band range with a confidence level. The pronunciation model's agreement with
expert scores is measured in evals/REPORT.md; the IELTS mapping itself is uncalibrated against
official IELTS scores, and every estimate is labelled as such in the UI.
"""

from typing import Any

MIN_WORDS = 25
VERSION = "v1-features"
CRITERIA = ("fluency", "lexical", "grammar", "pronunciation")


def _interp(x: float, points: list[tuple[float, float]]) -> float:
    """Piecewise-linear interpolation through (x, band) points, clamped at both ends."""
    points = sorted(points)
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def _half(x: float) -> float:
    return round(x * 2) / 2


def _range(estimate: float, basis: list[str], confidence: str = "medium") -> dict[str, Any]:
    estimate = min(max(estimate, 3.0), 8.5)
    mid = _half(estimate)
    spread = 1.0 if confidence == "low" else 0.5
    return {
        "low": max(mid - spread, 0.0),
        "high": min(mid + spread, 9.0),
        "mid": mid,
        "basis": basis,
        "confidence": confidence,
    }


def estimate_bands(metrics: dict, feedback: dict | None) -> dict[str, Any]:
    words = metrics.get("word_count", 0)
    result: dict[str, Any] = {"version": VERSION, "calibrated": False}
    if words < MIN_WORDS:
        for criterion in CRITERIA:
            result[criterion] = None
        result["overall"] = None
        result["reason"] = f"Answer too short to estimate (at least {MIN_WORDS} words needed)."
        return result

    # ---------------------------------------------------------------- Fluency and coherence
    rate = _interp(metrics["speech_rate_wpm"], [(60, 4.0), (90, 5.0), (115, 6.0), (135, 7.0), (155, 8.0)])
    run = _interp(metrics["mean_length_of_run"], [(2, 4.0), (4, 5.0), (6, 6.0), (9, 7.0), (12, 8.0)])
    fillers = _interp(metrics["fillers_per_min"], [(0, 8.0), (2, 7.0), (5, 6.0), (9, 5.0), (14, 4.0)])
    long_pauses_per_min = metrics["long_pause_count"] / max(metrics["speaking_time_s"] / 60, 0.1)
    long_pauses = _interp(long_pauses_per_min, [(0, 8.0), (1, 7.0), (2.5, 6.0), (4, 5.0), (6, 4.0)])
    fluency = 0.3 * rate + 0.3 * run + 0.2 * fillers + 0.2 * long_pauses
    basis = ["speech rate", "length of runs", "fillers", "long pauses"]

    relevance = metrics.get("relevance") or (feedback or {}).get("coherence", {}).get("relevance")
    if relevance == "partly_on_topic":
        fluency -= 0.5
    elif relevance == "off_topic":
        fluency -= 1.0
    if relevance:
        basis.append("relevance to the question")

    if "linking_types_used" in metrics:
        fluency += _interp(metrics["linking_types_used"], [(0, -0.5), (2, 0.0), (4, 0.3), (6, 0.5)])
        basis.append("range of linking devices")
    elif feedback:
        linking = len(set(feedback["coherence"]["linking_words_used"]))
        fluency += _interp(linking, [(0, -0.5), (2, 0.0), (5, 0.5)])
        basis.append("linking words")

    coverage = metrics.get("cue_card_coverage") or []
    if coverage:
        share = sum(c["covered"] for c in coverage) / len(coverage)
        fluency += _interp(share, [(0.0, -0.5), (0.5, -0.2), (0.75, 0.0), (1.0, 0.2)])
        basis.append("cue-card points covered")
    result["fluency"] = _range(fluency, basis)

    # ---------------------------------------------------------------- Lexical resource
    diversity = _interp(metrics["lexical_diversity_mtld"], [(20, 4.0), (35, 5.0), (50, 6.0), (70, 7.0), (90, 8.0)])
    less_common = _interp(metrics["less_common_share"], [(0.0, 4.5), (0.04, 5.5), (0.08, 6.5), (0.13, 7.5), (0.18, 8.0)])
    lexical = 0.55 * diversity + 0.45 * less_common
    basis = ["lexical diversity (MTLD)", "less common words"]
    if feedback:
        lexical -= 0.15 * min(len(feedback["vocabulary"]), 4)
        basis.append("word choice issues")
    result["lexical"] = _range(lexical, basis)

    # ---------------------------------------------------------------- Grammatical range and accuracy
    complex_types = metrics.get("complex_types_used", 0)
    range_band = _interp(complex_types, [(0, 4.5), (1, 5.5), (2, 6.0), (3, 6.5), (4, 7.5), (5, 8.0)])
    if feedback:
        errors_per_100 = 100 * len(feedback["grammar"]) / max(words, 1)
        accuracy = _interp(errors_per_100, [(0, 8.0), (1.5, 7.0), (3.5, 6.0), (6, 5.0), (9, 4.0)])
        result["grammar"] = _range(0.65 * accuracy + 0.35 * range_band, ["errors per 100 words", "range of complex structures"])
    elif "complex_types_used" in metrics:
        result["grammar"] = _range(range_band, ["range of complex structures (accuracy not checked)"], confidence="low")
    else:
        result["grammar"] = None

    # ---------------------------------------------------------------- Pronunciation
    model_score = metrics.get("pronunciation_score")
    if model_score is not None:
        from .pronunciation import score_to_band

        pron = score_to_band(model_score)
        basis = ["pronunciation model trained on expert scores (speechocean762)"]
        confidence = "medium"
    else:
        confidence_band = _interp(metrics["mean_word_confidence"], [(0.6, 4.0), (0.75, 5.0), (0.85, 6.0), (0.92, 7.0), (0.96, 8.0)])
        unclear = _interp(metrics["unclear_share"], [(0.0, 8.0), (0.03, 7.0), (0.08, 6.0), (0.15, 5.0), (0.25, 4.0)])
        pron = 0.5 * confidence_band + 0.5 * unclear
        basis = ["recognition confidence (clarity proxy)"]
        confidence = "low"
    if metrics.get("pitch_variation_st"):
        if metrics.get("monotone"):
            pron -= 0.5
        basis.append("intonation (pitch variation)")
    result["pronunciation"] = _range(pron, basis, confidence)

    present = [result[c]["mid"] for c in CRITERIA if result[c]]
    if len(present) == 4:
        overall = _half(sum(present) / 4)
        result["overall"] = {"low": max(overall - 0.5, 0.0), "high": min(overall + 0.5, 9.0), "mid": overall}
    else:
        result["overall"] = None
    return result


def level_hint(bands: dict) -> str:
    mids = [bands[c]["mid"] for c in ("fluency", "lexical", "pronunciation") if bands.get(c)]
    return f"around band {_half(sum(mids) / len(mids))}" if mids else "unknown"


def cefr_from_band(band: float | None) -> str | None:
    """Approximate IELTS-to-CEFR alignment published by IELTS (band ranges per CEFR level)."""
    if band is None:
        return None
    if band >= 8.5:
        return "C2"
    if band >= 7.0:
        return "C1"
    if band >= 5.5:
        return "B2"
    if band >= 4.0:
        return "B1"
    return "A2"
