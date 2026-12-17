"""The analysis pipeline for one spoken answer."""

import time
from dataclasses import asdict
from pathlib import Path

from .analysis.bands import MIN_WORDS, estimate_bands, level_hint
from .analysis.clarity import clarity_metrics
from .analysis.feedback import generate_feedback
from .analysis.fluency import fluency_metrics
from .analysis.lexical import lexical_metrics
from .questions import Question
from .speech.transcriber import transcriber


def analyse(audio_path: Path, question: Question) -> dict:
    timings: dict[str, float] = {}

    t0 = time.perf_counter()
    result = transcriber.transcribe(audio_path)
    timings["transcription_s"] = round(time.perf_counter() - t0, 2)

    t1 = time.perf_counter()
    metrics = {
        **fluency_metrics(result.words, result.duration_s),
        **lexical_metrics(result.text),
        **clarity_metrics(result.words),
    }
    timings["measurement_s"] = round(time.perf_counter() - t1, 3)

    preliminary = estimate_bands(metrics, feedback=None)
    if metrics["word_count"] < MIN_WORDS:
        feedback = {"status": "too_short", "feedback": None, "dropped_unverified": 0}
    else:
        t2 = time.perf_counter()
        feedback = generate_feedback(
            part=question.part,
            question=question.text,
            transcript=result.text,
            metrics=metrics,
            level_hint=level_hint(preliminary),
        )
        timings["feedback_s"] = round(time.perf_counter() - t2, 2)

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
