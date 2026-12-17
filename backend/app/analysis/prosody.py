"""Prosody: intonation and stress from the audio signal (Praat via Parselmouth).

IELTS Pronunciation rewards using intonation and stress to convey meaning. A flat pitch
contour ("monotone") and even loudness on every word make speech harder to follow.

Measured on voiced frames only:
- pitch_mean_hz, pitch_range_st: 10th to 90th percentile pitch span, in semitones
- pitch_variation_st: standard deviation of pitch in semitones (main monotony measure)
- intensity_variation_db: standard deviation of loudness across voiced frames (stress contrast)
- voiced_share: share of frames with voicing
A downsampled pitch contour is returned for the report chart.
"""

import math

import numpy as np

SAMPLE_RATE = 16_000
MONOTONE_ST = 2.0  # below about 2 semitones of variation, speech sounds flat


def _semitones(hz: np.ndarray, ref: float) -> np.ndarray:
    return 12 * np.log2(hz / ref)


def prosody_metrics(audio: np.ndarray | None, sample_rate: int = SAMPLE_RATE, contour_points: int = 120) -> dict:
    empty = {
        "pitch_mean_hz": 0.0,
        "pitch_range_st": 0.0,
        "pitch_variation_st": 0.0,
        "intensity_variation_db": 0.0,
        "voiced_share": 0.0,
        "monotone": False,
        "pitch_contour": [],
    }
    if audio is None or len(audio) < sample_rate * 0.5:
        return empty
    try:
        import parselmouth
    except ImportError:  # optional dependency
        return empty

    sound = parselmouth.Sound(audio.astype(np.float64), sampling_frequency=sample_rate)
    pitch = sound.to_pitch_ac(time_step=0.01, pitch_floor=75, pitch_ceiling=500)
    f0 = pitch.selected_array["frequency"]
    times = pitch.xs()
    voiced = f0 > 0
    if voiced.sum() < 10:
        return empty

    hz = f0[voiced]
    median = float(np.median(hz))
    st = _semitones(hz, median)
    # Robust spread: drop octave-jump errors beyond 12 semitones from the median
    st = st[np.abs(st) < 12]
    if len(st) < 10:
        return empty

    intensity = sound.to_intensity(time_step=0.01)
    db = intensity.values[0]
    db_times = intensity.xs()
    voiced_times = times[voiced]
    idx = np.clip(np.searchsorted(db_times, voiced_times), 0, len(db) - 1)
    voiced_db = db[idx]
    voiced_db = voiced_db[np.isfinite(voiced_db)]

    variation = float(np.std(st))
    contour = []
    step = max(len(times) // contour_points, 1)
    for i in range(0, len(times), step):
        window = f0[i : i + step]
        v = window[window > 0]
        contour.append({"t": round(float(times[i]), 2), "st": round(float(_semitones(np.array([np.median(v)]), median)[0]), 2) if len(v) else None})

    return {
        "pitch_mean_hz": round(float(np.mean(hz)), 1),
        "pitch_range_st": round(float(np.percentile(st, 90) - np.percentile(st, 10)), 2),
        "pitch_variation_st": round(variation, 2),
        "intensity_variation_db": round(float(np.std(voiced_db)), 2) if len(voiced_db) else 0.0,
        "voiced_share": round(float(voiced.mean()), 3),
        "monotone": bool(variation < MONOTONE_ST),
        "pitch_contour": contour,
    }


def _safe(x: float) -> float:
    return 0.0 if x is None or (isinstance(x, float) and math.isnan(x)) else x
