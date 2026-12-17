"""The analysis pipeline for one spoken answer.

    audio ─▶ decode (16 kHz mono) ─▶ Whisper (verbatim, word timings)
                                        │
          ┌──────────────┬──────────────┼───────────────┬────────────────┐
          ▼              ▼              ▼               ▼                ▼
      fluency       vocabulary     prosody (Praat)  coherence       grammar range
                                        │          (embeddings)
                                        ▼
                         pronunciation model (LightGBM)
                                        ▼
                     language check (Gemini, optional) + evidence filter
                                        ▼
                                band estimates v1

Independent stages after transcription run in parallel threads (Praat, ONNX Runtime and
NumPy release the GIL). Stage timings are recorded on every answer and exported to /metrics.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from . import observability
from .analysis.bands import MIN_WORDS, estimate_bands, level_hint
from .analysis.clarity import clarity_metrics
from .analysis.coherence import coherence_metrics
from .analysis.feedback import generate_feedback
from .analysis.fluency import fluency_metrics
from .analysis.grammar_range import grammar_range_metrics
from .analysis.lexical import lexical_metrics
from .analysis.pronunciation import pronunciation_features, scorer, word_heatmap
from .analysis.prosody import prosody_metrics
from .questions import Question
from .speech.transcriber import Transcription, transcriber

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="analysis")


def _timed(name: str, timings: dict, fn, *args):
    t = time.perf_counter()
    try:
        return fn(*args)
    finally:
        timings[name] = round(time.perf_counter() - t, 3)


def analyse(audio_path: Path, question: Question) -> dict:
    timings: dict[str, float] = {}
    t0 = time.perf_counter()
    result = transcriber.transcribe(audio_path)
    timings["transcription_s"] = round(time.perf_counter() - t0, 2)
    out = analyse_transcription(result, question, timings)
    timings["total_s"] = round(time.perf_counter() - t0, 2)
    for stage, seconds in timings.items():
        observability.observe_stage(stage, seconds)
    return out


def analyse_transcription(result: Transcription, question: Question, timings: dict | None = None) -> dict:
    timings = timings if timings is not None else {}

    f_prosody = _pool.submit(_timed, "prosody_s", timings, prosody_metrics, result.audio)
    f_coherence = _pool.submit(_timed, "coherence_s", timings, coherence_metrics, question.text, question.bullets, result.text)

    t1 = time.perf_counter()
    metrics = {
        **fluency_metrics(result.words, result.duration_s),
        **lexical_metrics(result.text),
        **clarity_metrics(result.words),
        **grammar_range_metrics(result.text),
    }
    timings["measurement_s"] = round(time.perf_counter() - t1, 3)

    prosody = f_prosody.result()
    metrics.update(prosody)
    metrics.update(f_coherence.result())

    t2 = time.perf_counter()
    features = pronunciation_features(result.words, prosody)
    score = scorer.predict(features)
    metrics["pronunciation_score"] = round(score, 2) if score is not None else None
    metrics["pronunciation_model"] = scorer.version
    metrics["word_clarity"] = word_heatmap(result.words)
    timings["pronunciation_s"] = round(time.perf_counter() - t2, 3)

    preliminary = estimate_bands(metrics, feedback=None)
    if metrics["word_count"] < MIN_WORDS:
        feedback = {"status": "too_short", "feedback": None, "dropped_unverified": 0}
    else:
        t3 = time.perf_counter()
        compact = {k: v for k, v in metrics.items() if not isinstance(v, (list, dict))}
        feedback = generate_feedback(
            part=question.part,
            question=question.text,
            transcript=result.text,
            metrics=compact,
            level_hint=level_hint(preliminary),
        )
        timings["feedback_s"] = round(time.perf_counter() - t3, 2)

    bands = estimate_bands(metrics, feedback["feedback"])
    metrics["dropped_unverified_feedback"] = feedback["dropped_unverified"]
    metrics["timings"] = timings
    return {
        "transcript": result.text,
        "words": [asdict(w) for w in result.words],
        "duration_s": result.duration_s,
        "metrics": metrics,
        "bands": bands,
        "feedback": feedback["feedback"],
        "feedback_status": feedback["status"],
    }
