"""Model evaluations: need the speech and embedding models, so they run locally, not in CI.

    python evals/run_models.py relevance   # embedding relevance: ROC AUC, threshold tuning
    python evals/run_models.py asr         # Whisper WER, filler recall with/without prompt, latency
    python evals/run_models.py all

Results go to evals/results/{relevance,asr}.json; evals/make_report.py turns them into REPORT.md.
The ASR suite synthesises its audio with the Windows speech voices (System.Speech), so it runs
on Windows; the WAV files are cached outside the repository.
"""

import json
import os
import subprocess
import sys
import time
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

DATA = Path(__file__).parent / "data"
RESULTS = Path(__file__).parent / "results"
CACHE = Path(os.environ.get("AUGUS_CACHE", Path.home() / ".cache" / "augus")) / "asr_eval"


def _auc(y: list[int], p: list[float]) -> float:
    pos = [s for s, t in zip(p, y) if t]
    neg = [s for s, t in zip(p, y) if not t]
    return sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / (len(pos) * len(neg))


# ------------------------------------------------------------------ relevance


def eval_relevance() -> dict:
    from app.analysis import coherence

    items = json.loads((DATA / "relevance.json").read_text(encoding="utf-8"))["items"]
    n = len(items)
    pairs = [(it["q"], it["a"], 1) for it in items]
    # Negatives: each answer against two questions from other topics (fixed offsets, reproducible)
    for i, it in enumerate(items):
        for off in (7, 19):
            pairs.append((items[(i + off) % n]["q"], it["a"], 0))

    texts = []
    for q, a, _ in pairs:
        texts += [coherence._query(q), a]
    vectors = coherence.embedder.embed(texts)
    if vectors is None:
        raise SystemExit("embedding model unavailable")
    scores = [float(vectors[2 * i] @ vectors[2 * i + 1]) for i in range(len(pairs))]
    y = [p[2] for p in pairs]

    def acc(threshold: float) -> float:
        return float(np.mean([(s >= threshold) == bool(t) for s, t in zip(scores, y)]))

    grid = np.round(np.arange(0.40, 0.80, 0.005), 3)
    # Youden's J: maximise TPR - FPR
    best = max(grid, key=lambda t: np.mean([s >= t for s, t_ in zip(scores, y) if t_]) - np.mean([s >= t for s, t_ in zip(scores, y) if not t_]))
    pos, neg = np.array([s for s, t in zip(scores, y) if t]), np.array([s for s, t in zip(scores, y) if not t])
    return {
        "model": coherence.get_settings().embedding_model,
        "n_positive": len(pos),
        "n_negative": len(neg),
        "roc_auc": round(_auc(y, scores), 3),
        "positive_similarity": {"mean": round(float(pos.mean()), 3), "p10": round(float(np.percentile(pos, 10)), 3)},
        "negative_similarity": {"mean": round(float(neg.mean()), 3), "p90": round(float(np.percentile(neg, 90)), 3)},
        "threshold_in_use": coherence.RELEVANT_THRESHOLD,
        "accuracy_at_threshold_in_use": round(acc(coherence.RELEVANT_THRESHOLD), 3),
        "best_threshold_youden": float(best),
        "accuracy_at_best_threshold": round(acc(float(best)), 3),
        "recall_on_topic_at_best": round(float(np.mean(pos >= best)), 3),
        "false_on_topic_rate_at_best": round(float(np.mean(neg >= best)), 3),
    }


# ------------------------------------------------------------------ ASR


def _synthesise(items: list[dict]) -> list[Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, item in enumerate(items):
        path = CACHE / f"sample_{i:02d}.wav"
        paths.append(path)
        if path.exists():
            continue
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.SelectVoice('Microsoft {item['voice']} Desktop');"
            f"$s.SetOutputToWaveFile('{path}');"
            "$s.Speak([Console]::In.ReadToEnd()); $s.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", script], input=item["text"], text=True, check=True)
    return paths


def eval_asr() -> dict:
    import jiwer

    from app.analysis.text import FILLERS, tokens
    from app.config import get_settings
    from app.speech.audio import SAMPLE_RATE, load_audio
    from app.speech.transcriber import VERBATIM_PROMPT, transcriber

    items = json.loads((DATA / "asr_scripts.json").read_text(encoding="utf-8"))["items"]
    paths = _synthesise(items)
    audios = [load_audio(p) for p in paths]
    transcriber.transcribe_array(audios[0][: SAMPLE_RATE * 2])  # load the model outside the timings

    def norm(text: str) -> str:
        return " ".join(tokens(text))

    def fillers(text: str) -> int:
        return sum(t in FILLERS for t in tokens(text))

    def repeats(text: str) -> int:
        """Repeated words or two-word phrases: "I, I" or "I think, I think"."""
        t = [w for w in tokens(text) if w not in FILLERS]
        one = sum(t[i] == t[i + 1] for i in range(len(t) - 1))
        two = sum(t[i : i + 2] == t[i + 2 : i + 4] for i in range(len(t) - 3))
        return one + two

    runs = {}
    for label, prompt in (("verbatim_prompt", VERBATIM_PROMPT), ("no_prompt", None)):
        refs, hyps, latency, rtf = [], [], [], []
        ref_fill = hyp_fill = ref_rep = hyp_rep = 0
        for item, audio in zip(items, audios):
            start = time.perf_counter()
            hyp = transcriber.transcribe_array(audio, prompt=prompt).text
            elapsed = time.perf_counter() - start
            latency.append(elapsed)
            rtf.append(elapsed / (len(audio) / SAMPLE_RATE))
            refs.append(norm(item["text"]))
            hyps.append(norm(hyp))
            ref_fill += fillers(item["text"])
            hyp_fill += min(fillers(hyp), fillers(item["text"]))
            ref_rep += repeats(item["text"])
            hyp_rep += min(repeats(hyp), repeats(item["text"]))
        runs[label] = {
            "wer": round(jiwer.wer(refs, hyps), 3),
            "wer_without_fillers": round(jiwer.wer([" ".join(w for w in r.split() if w not in FILLERS) for r in refs], [" ".join(w for w in h.split() if w not in FILLERS) for h in hyps]), 3),
            "filler_recall": round(hyp_fill / max(ref_fill, 1), 3),
            "repetition_recall": round(hyp_rep / max(ref_rep, 1), 3),
            "latency_p50_s": round(float(np.percentile(latency, 50)), 2),
            "latency_p95_s": round(float(np.percentile(latency, 95)), 2),
            "real_time_factor": round(float(np.mean(rtf)), 3),
        }
    settings = get_settings()
    return {
        "model": f"faster-whisper {settings.whisper_model} ({settings.whisper_compute_type}, {settings.whisper_device})",
        "n_clips": len(items),
        "audio_seconds": round(sum(len(a) for a in audios) / SAMPLE_RATE, 1),
        "speech_source": "Windows SAPI voices (David, Zira) reading disfluent scripts",
        "cpu_threads": os.cpu_count(),
        **runs,
    }


# ------------------------------------------------------------------ reading aloud, end to end

# Planted mistakes per passage: (word to replace, replacement) and a phrase to skip.
READING_CASES = {
    "b-morning": {"swap": [("glass", "class"), ("bread", "bed")], "skip": "and get dressed"},
    "i-phone": {"swap": [("bright", "white"), ("brain", "train")], "skip": "and scroll through social media"},
    "u-plastic": {"swap": [("cheap", "sheep"), ("rivers", "livers")], "skip": "in the deepest parts of the ocean,"},
    "a-memory": {"swap": [("video", "radio"), ("subtle", "simple")], "skip": "emotions and information acquired later."},
    "b-market": {"swap": [("fish", "dish"), ("small", "tall")], "skip": "so we buy some for lunch."},
    "b-friend": {"swap": [("hair", "chair"), ("kind", "kid")], "skip": "because we both love sports."},
    "i-city": {"swap": [("quiet", "quite"), ("noisy", "nosy")], "skip": "and most people travelled by bicycle."},
    "i-trip": {"swap": [("narrow", "marrow"), ("cool", "cold")], "skip": "and watched the clouds move across the valley."},
    "u-remote": {"swap": [("common", "comment"), ("separate", "desperate")], "skip": "since nobody has to commute."},
    "u-language": {"swap": [("advantages", "advances"), ("lack", "like")], "skip": "even for fifteen minutes a day,"},
    "a-attention": {"swap": [("scarce", "scared"), ("profound", "pronounced")], "skip": "while undermining our capacity for sustained concentration."},
    "a-cities": {"swap": [("shaded", "shared"), ("linger", "longer")], "skip": "and isolate vulnerable groups."},
}


def eval_reading() -> dict:
    from app.reading.passages import PASSAGES
    from app.reading.scoring import score_reading
    from app.speech.audio import load_audio
    from app.speech.transcriber import transcriber

    rows = []
    clean_words = clean_flagged = clean_unclear = 0
    planted = detected = flagged_total = flagged_true = detected_or_unclear = 0
    for i, (pid, case) in enumerate(READING_CASES.items()):
        p = PASSAGES[pid]
        # 1) the exact text: every flagged word is a false alarm
        path = _synthesise_one(f"read_{pid}_clean", "Zira" if i % 2 else "David", p.text)
        clean = score_reading(p, transcriber.transcribe_array(load_audio(path)).words)
        false_alarms = clean["counts"]["misread"] + clean["counts"]["skipped"]
        clean_words += clean["counts"]["words"]
        clean_flagged += false_alarms
        clean_unclear += clean["counts"]["unclear"]
        # 2) with planted mistakes
        text = p.text
        for old, new in case["swap"]:
            text = text.replace(f" {old}", f" {new}", 1)
        text = text.replace(case["skip"], "", 1).replace("  ", " ")
        path = _synthesise_one(f"read_{pid}_errors", "David" if i % 2 else "Zira", text)
        r = score_reading(p, transcriber.transcribe_array(load_audio(path)).words)
        expected = {old for old, _ in case["swap"]} | {w.strip(",.") for w in case["skip"].split()}
        flagged = {m["word"].lower() for m in r["misread"]} | {w.lower() for w in r["skipped"]}
        planted += len(expected)
        detected += len(expected & flagged)
        flagged_total += len(flagged)
        flagged_true += len(expected & flagged)
        detected_or_unclear += len(expected & (flagged | {w.lower() for w in r["unclear"]}))
        rows.append({
            "passage": pid, "level": p.level,
            "clean_accuracy": clean["accuracy"], "clean_false_alarms": false_alarms, "clean_overall": clean["overall"],
            "planted": sorted(expected), "missed": sorted(expected - flagged), "extra_flags": sorted(flagged - expected),
            "errors_overall": r["overall"],
        })
    return {
        "method": "Windows voices read each passage exactly, then again with 2 misread words and 1 skipped phrase planted; "
                  "audio goes through the full pipeline (Whisper, alignment, scoring)",
        "passages": len(rows),
        "false_alarm_rate_clean": round(clean_flagged / clean_words, 4),
        "clean_reading_accuracy_mean": round(sum(r["clean_accuracy"] for r in rows) / len(rows), 3),
        "error_detection_recall": round(detected / planted, 3),
        "error_detection_precision": round(flagged_true / max(flagged_total, 1), 3),
        "recall_counting_unclear": round(detected_or_unclear / planted, 3),
        "unclear_rate_clean": round(clean_unclear / clean_words, 4),
        "voices": "Microsoft David and Zira (en-US); no British SAPI voice is installed on the eval machine",
        "rows": rows,
    }


def _synthesise_one(name: str, voice: str, text: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{name}_{zlib.crc32(text.encode()):08x}.wav"  # new audio whenever the text changes
    if not path.exists():
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.SelectVoice('Microsoft {voice} Desktop');"
            f"$s.SetOutputToWaveFile('{path}');"
            "$s.Speak([Console]::In.ReadToEnd()); $s.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", script], input=text, text=True, check=True)
    return path


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name, fn in (("relevance", eval_relevance), ("asr", eval_asr), ("reading", eval_reading)):
        if which in (name, "all"):
            result = fn()
            (RESULTS / f"{name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
            print(name, json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
