"""Band estimates (version 0: rule-based, uncalibrated).

Each criterion is mapped from measured features with simple piecewise-linear rules
anchored on typical values reported for learners at different levels. The output is a
range (estimate ± 0.5, in half bands), always labelled as an uncalibrated estimate.
These rules are replaced by trained, calibrated estimators in a later milestone; the
calibration results will be published alongside them.
"""

from typing import Any

MIN_WORDS = 25
VERSION = "v0-rules-uncalibrated"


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


def _range(estimate: float, basis: list[str]) -> dict[str, Any]:
    estimate = min(max(estimate, 3.0), 8.5)
    mid = _half(estimate)
    return {"low": max(mid - 0.5, 0.0), "high": min(mid + 0.5, 9.0), "mid": mid, "basis": basis}


def estimate_bands(metrics: dict, feedback: dict | None) -> dict[str, Any]:
    words = metrics.get("word_count", 0)
    result: dict[str, Any] = {"version": VERSION, "calibrated": False}
    if words < MIN_WORDS:
        for criterion in ("fluency", "lexical", "grammar", "pronunciation"):
            result[criterion] = None
        result["reason"] = f"Answer too short to estimate (at least {MIN_WORDS} words needed)."
        return result

    # Fluency and coherence
    rate = _interp(metrics["speech_rate_wpm"], [(60, 4.0), (90, 5.0), (115, 6.0), (135, 7.0), (155, 8.0)])
    run = _interp(metrics["mean_length_of_run"], [(2, 4.0), (4, 5.0), (6, 6.0), (9, 7.0), (12, 8.0)])
    fillers = _interp(metrics["fillers_per_min"], [(0, 8.0), (2, 7.0), (5, 6.0), (9, 5.0), (14, 4.0)])
    long_pauses_per_min = metrics["long_pause_count"] / max(metrics["speaking_time_s"] / 60, 0.1)
    long_pauses = _interp(long_pauses_per_min, [(0, 8.0), (1, 7.0), (2.5, 6.0), (4, 5.0), (6, 4.0)])
    fluency = 0.3 * rate + 0.3 * run + 0.2 * fillers + 0.2 * long_pauses
    basis = ["speech rate", "length of runs", "fillers", "long pauses"]
    if feedback:
        relevance = feedback["coherence"]["relevance"]
        if relevance == "partly_on_topic":
            fluency -= 0.5
        elif relevance == "off_topic":
            fluency -= 1.0
        linking = len(set(feedback["coherence"]["linking_words_used"]))
        fluency += _interp(linking, [(0, -0.5), (2, 0.0), (5, 0.5)])
        basis += ["relevance", "linking words"]
    result["fluency"] = _range(fluency, basis)

    # Lexical resource
    diversity = _interp(metrics["lexical_diversity_mtld"], [(20, 4.0), (35, 5.0), (50, 6.0), (70, 7.0), (90, 8.0)])
    less_common = _interp(metrics["less_common_share"], [(0.0, 4.5), (0.04, 5.5), (0.08, 6.5), (0.13, 7.5), (0.18, 8.0)])
    lexical = 0.55 * diversity + 0.45 * less_common
    basis = ["lexical diversity", "less common words"]
    if feedback:
        lexical -= 0.15 * min(len(feedback["vocabulary"]), 4)
        basis.append("word choice issues")
    result["lexical"] = _range(lexical, basis)

    # Grammatical range and accuracy needs the language check
    if feedback:
        errors_per_100 = 100 * len(feedback["grammar"]) / max(words, 1)
        grammar = _interp(errors_per_100, [(0, 8.0), (1.5, 7.0), (3.5, 6.0), (6, 5.0), (9, 4.0)])
        result["grammar"] = _range(grammar, ["errors per 100 words"])
    else:
        result["grammar"] = None

    # Pronunciation: clarity proxy only
    confidence = _interp(metrics["mean_word_confidence"], [(0.6, 4.0), (0.75, 5.0), (0.85, 6.0), (0.92, 7.0), (0.96, 8.0)])
    unclear = _interp(metrics["unclear_share"], [(0.0, 8.0), (0.03, 7.0), (0.08, 6.0), (0.15, 5.0), (0.25, 4.0)])
    result["pronunciation"] = _range(0.5 * confidence + 0.5 * unclear, ["recognition confidence (clarity proxy)"])

    present = [result[c]["mid"] for c in ("fluency", "lexical", "grammar", "pronunciation") if result[c]]
    if len(present) == 4:
        overall = _half(sum(present) / 4)
        result["overall"] = {"low": max(overall - 0.5, 0.0), "high": min(overall + 0.5, 9.0), "mid": overall}
    else:
        result["overall"] = None
    return result


def level_hint(bands: dict) -> str:
    mids = [bands[c]["mid"] for c in ("fluency", "lexical", "pronunciation") if bands.get(c)]
    return f"around band {_half(sum(mids) / len(mids))}" if mids else "unknown"
