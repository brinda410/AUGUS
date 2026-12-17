"""Clarity: a pronunciation proxy from speech-recognition confidence.

Words the recogniser was unsure about are often words a listener would also find
unclear. This is a proxy, not a pronunciation score: it is replaced by the
fine-tuned pronunciation model in a later milestone.
"""

from .fluency import Word
from .text import is_filler, normalise

LOW_CONFIDENCE = 0.5


def clarity_metrics(words: list[Word]) -> dict:
    content = [w for w in words if not is_filler(w.text) and normalise(w.text)]
    if not content:
        return {"mean_word_confidence": 0.0, "unclear_share": 0.0, "unclear_words": []}
    unclear = [w for w in content if w.probability < LOW_CONFIDENCE]
    return {
        "mean_word_confidence": round(sum(w.probability for w in content) / len(content), 3),
        "unclear_share": round(len(unclear) / len(content), 3),
        "unclear_words": sorted({normalise(w.text) for w in unclear}),
    }
