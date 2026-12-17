"""Fluency measurements computed from word-level timestamps.

Definitions follow common practice in second-language fluency research:
- silent pause: a gap of at least 0.25 s between consecutive words
- long pause: a gap of at least 1.0 s
- speech rate: words per minute over the whole answer, pauses included
- articulation rate: words per minute over time spent actually producing words
- mean length of run: average number of words between silent pauses
"""

from dataclasses import dataclass

from .text import is_filler, normalise

SILENT_PAUSE_S = 0.25
LONG_PAUSE_S = 1.0


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    probability: float = 1.0


def fluency_metrics(words: list[Word], total_duration_s: float) -> dict:
    if not words:
        return {
            "word_count": 0,
            "speaking_time_s": 0.0,
            "start_delay_s": round(total_duration_s, 2),
            "speech_rate_wpm": 0.0,
            "articulation_rate_wpm": 0.0,
            "pause_count": 0,
            "long_pause_count": 0,
            "mean_pause_s": 0.0,
            "pauses_per_min": 0.0,
            "mean_length_of_run": 0.0,
            "filler_count": 0,
            "fillers_per_min": 0.0,
            "repetition_count": 0,
            "pauses": [],
        }

    content = [w for w in words if not is_filler(w.text)]
    fillers = [w for w in words if is_filler(w.text)]

    speaking_time = max(words[-1].end - words[0].start, 0.01)
    phonation_time = max(sum(max(w.end - w.start, 0.0) for w in words), 0.01)
    minutes = speaking_time / 60

    pauses = []
    run_lengths, current_run = [], 0
    for index, (prev, nxt) in enumerate(zip(words, words[1:])):
        if not is_filler(prev.text):
            current_run += 1
        gap = nxt.start - prev.end
        if gap >= SILENT_PAUSE_S:
            pauses.append({"after_index": index, "start": round(prev.end, 2), "duration": round(gap, 2)})
            if current_run:
                run_lengths.append(current_run)
            current_run = 0
    if not is_filler(words[-1].text):
        current_run += 1
    if current_run:
        run_lengths.append(current_run)

    repetitions = 0
    for prev, nxt in zip(content, content[1:]):
        a, b = normalise(prev.text), normalise(nxt.text)
        if a and a == b:
            repetitions += 1

    pause_durations = [p["duration"] for p in pauses]
    return {
        "word_count": len(content),
        "speaking_time_s": round(speaking_time, 2),
        "start_delay_s": round(words[0].start, 2),
        "speech_rate_wpm": round(len(content) / minutes, 1),
        "articulation_rate_wpm": round(len(content) / (phonation_time / 60), 1),
        "pause_count": len(pauses),
        "long_pause_count": sum(d >= LONG_PAUSE_S for d in pause_durations),
        "mean_pause_s": round(sum(pause_durations) / len(pause_durations), 2) if pauses else 0.0,
        "pauses_per_min": round(len(pauses) / minutes, 1),
        "mean_length_of_run": round(sum(run_lengths) / len(run_lengths), 1) if run_lengths else 0.0,
        "filler_count": len(fillers),
        "fillers_per_min": round(len(fillers) / minutes, 1),
        "repetition_count": repetitions,
        "pauses": pauses,
    }
