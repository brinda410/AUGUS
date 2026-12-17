"""Offline evaluation suites: no models, no network, run in CI on every push.

    python evals/run_offline.py           # print results, write evals/results/offline.json
    python evals/run_offline.py --check   # also fail (exit 1) if any metric is below its floor

Suites
  grammar_range   precision / recall / F1 of the complex-structure detector on labelled sentences
  evidence        does the evidence filter keep real quotes and drop invented / corrected ones?
  examiner        structural compliance of the LangGraph examiner over 500 simulated tests
  learner         BKT next-observation prediction vs. majority and last-observation baselines
  bands           band estimator sanity: monotonic in the evidence, ranges contain the midpoint
"""

import json
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.examiner import (
    MAX_PROBES,
    PROBE_BELOW_WORDS,
    start_test,
    submit_answer,
    view,
)
from app.analysis.bands import estimate_bands
from app.analysis.grammar_range import COMPLEX, grammar_range_metrics
from app.analysis.text import contains_phrase
from app.learner.skills import (
    P_GUESS,
    P_INIT,
    P_LEARN,
    P_SLIP,
    bkt_update,
    predict_correct,
)
from app.questions import QUESTIONS

DATA = Path(__file__).parent / "data"
RESULTS = Path(__file__).parent / "results"

# Floors enforced by --check. Set a little below the current numbers so that a regression fails CI.
FLOORS = {
    "grammar_range.micro_f1": 0.92,
    "evidence.accuracy": 1.0,
    "examiner.compliance": 1.0,
    "learner.bkt_auc": 0.70,
    "learner.bkt_beats_majority": 1.0,
    "bands.monotonic": 1.0,
}


def _load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def _auc(y: list[int], p: list[float]) -> float:
    """Rank-based ROC AUC (Mann-Whitney U), ties counted half."""
    pos = [s for s, t in zip(p, y) if t]
    neg = [s for s, t in zip(p, y) if not t]
    if not pos or not neg:
        return float("nan")
    wins = sum((a > b) + 0.5 * (a == b) for a in pos for b in neg)
    return wins / (len(pos) * len(neg))


# ------------------------------------------------------------------ grammatical range


def eval_grammar_range() -> dict:
    items = _load("grammar_range.json")["items"]
    per: dict[str, dict[str, int]] = {k: {"tp": 0, "fp": 0, "fn": 0} for k in sorted(COMPLEX)}
    errors = []
    for item in items:
        gold = set(item["labels"])
        pred = set(grammar_range_metrics(item["text"])["complex_structures"])
        for k in COMPLEX:
            if k in pred and k in gold:
                per[k]["tp"] += 1
            elif k in pred:
                per[k]["fp"] += 1
            elif k in gold:
                per[k]["fn"] += 1
        if gold != pred:
            errors.append({"text": item["text"], "gold": sorted(gold), "pred": sorted(pred)})
    tp = sum(v["tp"] for v in per.values())
    fp = sum(v["fp"] for v in per.values())
    fn = sum(v["fn"] for v in per.values())
    precision, recall = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    by_label = {
        k: {"precision": round(v["tp"] / max(v["tp"] + v["fp"], 1), 3), "recall": round(v["tp"] / max(v["tp"] + v["fn"], 1), 3)}
        for k, v in per.items()
    }
    return {
        "n_sentences": len(items),
        "micro_precision": round(precision, 3),
        "micro_recall": round(recall, 3),
        "micro_f1": round(2 * precision * recall / max(precision + recall, 1e-9), 3),
        "by_label": by_label,
        "errors": errors,
    }


# ------------------------------------------------------------------ evidence filter


def eval_evidence() -> dict:
    data = _load("evidence.json")
    rows = []
    for item in data["items"]:
        kept = contains_phrase(data["transcript"], item["quote"])
        rows.append({"kind": item["kind"], "expected_keep": item["keep"], "kept": kept})
    correct = sum(r["kept"] == r["expected_keep"] for r in rows)
    fabricated = [r for r in rows if not r["expected_keep"]]
    return {
        "n_quotes": len(rows),
        "accuracy": round(correct / len(rows), 3),
        "fabrications_blocked": f"{sum(not r['kept'] for r in fabricated)}/{len(fabricated)}",
        "real_quotes_kept": f"{sum(r['kept'] for r in rows if r['expected_keep'])}/{sum(r['expected_keep'] for r in rows)}",
        "failures": [r for r in rows if r["kept"] != r["expected_keep"]],
    }


# ------------------------------------------------------------------ examiner agent


def _check_test(seed: int, rng: random.Random) -> list[str]:
    """Run one simulated test with random answer lengths; return the rules it broke."""
    problems = []
    state = start_test(seed)
    steps = state["steps"]
    parts = [s["part"] for s in steps]
    if parts != sorted(parts):
        problems.append("parts out of order")
    if parts.count(2) != 1:
        problems.append("not exactly one cue card")
    p1_topics = {s["topic"] for s in steps if s["part"] == 1}
    if len(p1_topics) != 2:
        problems.append("Part 1 should cover two topics")
    card = next(s for s in steps if s["part"] == 2)
    if any(QUESTIONS[s["question_id"]].follow_up_of != card["question_id"] for s in steps if s["part"] == 3):
        problems.append("Part 3 not linked to the cue card")
    if card["prep_s"] != 60 or card["max_s"] != 120:
        problems.append("Part 2 timing wrong")
    if "first part" not in state["script"]:
        problems.append("missing Part 1 introduction")

    probes = 0
    for _ in range(40):
        current = view(state)
        if current["finished"]:
            break
        step = current["step"]
        words = rng.choice([12, 30, 60, 120])
        before = len(state["steps"])
        state = submit_answer(state, None, "answer " * words, words, "on_topic")
        added = len(state["steps"]) - before
        should_probe = step["part"] == 3 and not step.get("probe") and words < PROBE_BELOW_WORDS and probes < MAX_PROBES
        if added and not should_probe:
            problems.append("probe asked when not needed")
        if should_probe and not added:
            problems.append("short Part 3 answer not probed")
        probes += added
        nxt = view(state)
        if not nxt["finished"] and nxt["step"]["part"] != step["part"] and "Part" not in nxt["script"] and len(nxt["script"]) <= len(nxt["step"]["text"]):
            problems.append("missing part introduction")
    if not state.get("finished"):
        problems.append("test did not finish")
    if probes > MAX_PROBES:
        problems.append("too many probes")
    if len(state.get("answers", [])) != len(state["steps"]):
        problems.append("answers and steps differ")
    return problems


def eval_examiner(n: int = 500) -> dict:
    rng = random.Random(7)
    failures: dict[str, int] = {}
    passed = 0
    for seed in range(n):
        problems = _check_test(seed, rng)
        passed += not problems
        for p in problems:
            failures[p] = failures.get(p, 0) + 1
    return {"n_tests": n, "compliance": round(passed / n, 3), "failures": failures}


# ------------------------------------------------------------------ learner model


def _simulate_learners(n_learners: int, n_steps: int, rng: random.Random) -> list[list[int]]:
    """Ground-truth BKT learners whose parameters differ from the model's (to avoid a tautology)."""
    seqs = []
    for _ in range(n_learners):
        learn = rng.uniform(0.05, 0.25)
        slip, guess = rng.uniform(0.05, 0.2), rng.uniform(0.1, 0.35)
        mastered = rng.random() < rng.uniform(0.2, 0.5)
        seq = []
        for _ in range(n_steps):
            seq.append(int(rng.random() < ((1 - slip) if mastered else guess)))
            mastered = mastered or rng.random() < learn
        seqs.append(seq)
    return seqs


def eval_learner() -> dict:
    rng = random.Random(11)
    seqs = _simulate_learners(400, 15, rng)
    y, p_bkt, p_last = [], [], []
    train_mean = np.mean([o for s in seqs[:200] for o in s])
    for seq in seqs[200:]:
        p = P_INIT
        for i, obs in enumerate(seq):
            y.append(obs)
            p_bkt.append(predict_correct(p))
            p_last.append(seq[i - 1] if i else train_mean)
            p = bkt_update(p, bool(obs))
    yv = np.array(y)
    majority = int(train_mean >= 0.5)
    acc = lambda pred: float(np.mean((np.array(pred) >= 0.5).astype(int) == yv))
    rmse = lambda pred: float(np.sqrt(np.mean((np.array(pred) - yv) ** 2)))
    return {
        "simulated_learners": 200,
        "observations": len(y),
        "params": {"init": P_INIT, "learn": P_LEARN, "slip": P_SLIP, "guess": P_GUESS},
        "bkt_auc": round(_auc(y, p_bkt), 3),
        "bkt_accuracy": round(acc(p_bkt), 3),
        "bkt_rmse": round(rmse(p_bkt), 3),
        "last_obs_auc": round(_auc(y, p_last), 3),
        "last_obs_accuracy": round(acc(p_last), 3),
        "majority_accuracy": round(float(np.mean(yv == majority)), 3),
        "majority_rmse": round(rmse([train_mean] * len(y)), 3),
        "bkt_beats_majority": float(rmse(p_bkt) < rmse([train_mean] * len(y))),
    }


# ------------------------------------------------------------------ band estimator


def _metrics(level: float) -> dict:
    """Synthetic metrics for a speaker of quality `level` in [0, 1]."""
    return {
        "word_count": int(40 + 120 * level), "speaking_time_s": 60, "speech_rate_wpm": 80 + 80 * level,
        "fillers_per_min": 12 - 10 * level, "long_pause_count": int(6 - 5 * level), "mean_length_of_run": 3 + 9 * level,
        "lexical_diversity_mtld": 30 + 60 * level, "less_common_share": 0.02 + 0.1 * level, "unclear_share": 0.15 - 0.13 * level, "mean_word_confidence": 0.65 + 0.3 * level,
        "linking_types_used": int(1 + 5 * level), "complex_types_used": int(5 * level), "relevance": "on_topic",
        "relevance_score": 0.6 + 0.2 * level, "pitch_variation_st": 1.5 + 3 * level, "monotone": level < 0.15,
        "pronunciation_score": 3 + 6 * level, "articulation_rate_wps": 2 + 2 * level,
    }


def eval_bands() -> dict:
    levels = np.linspace(0, 1, 11)
    series = {c: [] for c in ("fluency", "lexical", "grammar", "pronunciation", "overall")}
    contained = True
    for lv in levels:
        bands = estimate_bands(_metrics(float(lv)), None)
        for c in series:
            b = bands[c]
            series[c].append(b["mid"])
            contained &= b["low"] <= b["mid"] <= b["high"]
    monotonic = all(all(b >= a for a, b in zip(v, v[1:])) for v in series.values())
    return {
        "monotonic": float(monotonic),
        "ranges_contain_midpoint": contained,
        "overall_from_weakest_to_strongest": [series["overall"][0], series["overall"][-1]],
        "series": series,
    }


SUITES = {"grammar_range": eval_grammar_range, "evidence": eval_evidence, "examiner": eval_examiner, "learner": eval_learner, "bands": eval_bands}


def main() -> int:
    results = {name: fn() for name, fn in SUITES.items()}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "offline.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    failed = []
    for key, floor in FLOORS.items():
        suite, metric = key.split(".")
        value = results[suite][metric]
        ok = value >= floor
        failed += [] if ok else [key]
        print(f"{'PASS' if ok else 'FAIL'}  {key:32s} {value:<8} (floor {floor})")
    if "--check" in sys.argv and failed:
        print(f"{len(failed)} metric(s) below floor")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
