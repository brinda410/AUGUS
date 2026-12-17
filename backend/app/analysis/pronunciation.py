"""Pronunciation scoring with a model trained on speechocean762.

speechocean762 (Zhang et al., 2021; CC BY 4.0) holds 5,000 English utterances from 250
non-native speakers, each scored 0-10 by five experts for pronunciation accuracy,
fluency and prosody. AUGUS learns to predict the expert *accuracy* score from features
that are also available for free speech at run time:

- recogniser word confidence (mean, minimum, lower percentiles, share below thresholds)
- timing (articulation rate, mean word duration, pause share)
- prosody (pitch variation and range, loudness variation, voicing)

`pronunciation_features` is the single feature function used both by the training script
(`ml/pronunciation/train.py`) and by the live pipeline, so training and serving cannot drift.
The model is a LightGBM regressor; its evaluation (Pearson r, MAE, versus the earlier
confidence-only rule) is in `evals/REPORT.md`. Without a trained model file the app falls
back to the confidence rule and labels it as a proxy.
"""

import json
import logging
import threading
from pathlib import Path

import numpy as np

from ..config import get_settings
from .fluency import Word
from .text import is_filler, normalise

log = logging.getLogger(__name__)

FEATURES = [
    "conf_mean", "conf_min", "conf_p10", "conf_p25", "conf_median", "conf_std",
    "share_below_50", "share_below_70", "share_below_90",
    "word_dur_mean", "word_dur_std", "artic_rate_wps", "pause_share", "n_words",
    "pitch_variation_st", "pitch_range_st", "intensity_variation_db", "voiced_share",
]

MODEL_FILE = "pronunciation_lgbm.txt"
META_FILE = "pronunciation_meta.json"


def pronunciation_features(words: list[Word], prosody: dict) -> dict[str, float]:
    content = [w for w in words if normalise(w.text) and not is_filler(w.text)]
    if not content:
        return {name: 0.0 for name in FEATURES}
    conf = np.array([w.probability for w in content], dtype=float)
    dur = np.array([max(w.end - w.start, 0.0) for w in content], dtype=float)
    span = max(content[-1].end - content[0].start, 0.01)
    spoken = float(dur.sum())
    return {
        "conf_mean": float(conf.mean()),
        "conf_min": float(conf.min()),
        "conf_p10": float(np.percentile(conf, 10)),
        "conf_p25": float(np.percentile(conf, 25)),
        "conf_median": float(np.median(conf)),
        "conf_std": float(conf.std()),
        "share_below_50": float((conf < 0.5).mean()),
        "share_below_70": float((conf < 0.7).mean()),
        "share_below_90": float((conf < 0.9).mean()),
        "word_dur_mean": float(dur.mean()),
        "word_dur_std": float(dur.std()),
        "artic_rate_wps": float(len(content) / max(spoken, 0.01)),
        "pause_share": float(max(span - spoken, 0.0) / span),
        "n_words": float(len(content)),
        "pitch_variation_st": float(prosody.get("pitch_variation_st", 0.0)),
        "pitch_range_st": float(prosody.get("pitch_range_st", 0.0)),
        "intensity_variation_db": float(prosody.get("intensity_variation_db", 0.0)),
        "voiced_share": float(prosody.get("voiced_share", 0.0)),
    }


def score_to_band(score_0_10: float) -> float:
    """Map the speechocean762 0-10 accuracy scale onto IELTS bands.

    speechocean762 anchors: 9-10 "excellent", 7-8 "good, some mistakes", 5-6 "understandable with
    many errors", 3-4 "poor", 0-2 "unintelligible". These are mapped to bands 8.5, 7, 5.5, 4 and 3.
    """
    points = [(2.0, 3.0), (4.0, 4.0), (6.0, 5.5), (8.0, 7.0), (9.5, 8.5)]
    x = float(score_0_10)
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


class PronunciationScorer:
    def __init__(self) -> None:
        self._booster = None
        self._meta: dict | None = None
        self._tried = False
        self._lock = threading.Lock()

    def _load(self) -> None:
        with self._lock:
            if self._tried:
                return
            self._tried = True
            model_dir: Path = get_settings().model_dir
            model_path, meta_path = model_dir / MODEL_FILE, model_dir / META_FILE
            if not model_path.exists():
                log.info("No trained pronunciation model at %s; using the confidence proxy", model_path)
                return
            try:
                import lightgbm as lgb

                self._booster = lgb.Booster(model_file=str(model_path))
                self._meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
            except Exception:
                log.exception("Could not load the pronunciation model")
                self._booster = None

    @property
    def available(self) -> bool:
        self._load()
        return self._booster is not None

    @property
    def version(self) -> str | None:
        self._load()
        return (self._meta or {}).get("version") if self._booster is not None else None

    def predict(self, features: dict[str, float]) -> float | None:
        """Predicted expert accuracy score on the 0-10 scale, or None without a model."""
        self._load()
        if self._booster is None:
            return None
        names = (self._meta or {}).get("features", FEATURES)
        row = np.array([[features.get(n, 0.0) for n in names]], dtype=float)
        return float(np.clip(self._booster.predict(row)[0], 0.0, 10.0))


scorer = PronunciationScorer()


def word_heatmap(words: list[Word]) -> list[dict]:
    """Per-word clarity levels for the transcript heatmap (good / check / unclear)."""
    out = []
    for i, w in enumerate(words):
        if is_filler(w.text) or not normalise(w.text):
            continue
        level = "good" if w.probability >= 0.8 else "check" if w.probability >= 0.5 else "unclear"
        out.append({"index": i, "word": normalise(w.text), "confidence": round(w.probability, 3), "level": level})
    return out
