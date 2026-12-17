"""Coherence: relevance to the question, cue-card coverage and linking devices.

- Relevance: cosine similarity between sentence embeddings of the question and the answer
  (BAAI/bge-small-en-v1.5 via fastembed, ONNX Runtime on CPU, ~130 MB). The decision
  threshold is chosen and evaluated in `evals/relevance_eval.py`.
- Cue-card coverage (Part 2): for each bullet point, the best similarity to any answer
  sentence; a bullet counts as covered above the coverage threshold.
- Linking devices: discourse markers grouped by function, a core IELTS Fluency and
  Coherence descriptor ("uses a range of connectives and discourse markers").
"""

import logging
import re
import threading

import numpy as np

from ..config import get_settings
from .text import tokens

log = logging.getLogger(__name__)

# Tuned by evals/run_models.py relevance (Youden's J on 40 on-topic / 80 off-topic pairs, AUC 0.987)
RELEVANT_THRESHOLD = 0.58
PARTLY_THRESHOLD = 0.50
COVERED_THRESHOLD = 0.58

MARKERS: dict[str, list[str]] = {
    "sequencing": ["first", "firstly", "first of all", "secondly", "then", "after that", "afterwards", "next", "finally", "to begin with", "at first", "later on", "eventually"],
    "contrast": ["but", "however", "although", "though", "even though", "on the other hand", "whereas", "while", "yet", "despite", "in spite of", "having said that", "nevertheless"],
    "cause_effect": ["because", "since", "so", "therefore", "as a result", "that's why", "due to", "which means", "consequently", "thanks to"],
    "example": ["for example", "for instance", "such as", "like when", "a good example", "in particular", "especially"],
    "addition": ["also", "and also", "as well", "in addition", "moreover", "what's more", "besides", "not only", "on top of that", "apart from that"],
    "opinion": ["i think", "i believe", "in my opinion", "personally", "i'd say", "i would say", "from my point of view", "as far as i'm concerned", "i feel"],
    "conclusion": ["overall", "in short", "to sum up", "all in all", "in the end", "so basically", "at the end of the day", "that's why"],
    "clarifying": ["i mean", "in other words", "what i mean is", "to put it another way", "actually", "to be honest"],
}

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def linking_devices(transcript: str) -> dict:
    words = tokens(transcript)
    text = " " + " ".join(words) + " "
    found: dict[str, list[str]] = {}
    total = 0
    for category, phrases in MARKERS.items():
        hits = []
        for phrase in phrases:
            count = text.count(" " + phrase + " ")
            if count:
                hits.append(phrase)
                total += count
        if hits:
            found[category] = hits
    per_100 = 100 * total / max(len(words), 1)
    return {
        "linking_by_type": found,
        "linking_types_used": len(found),
        "linking_count": total,
        "linking_per_100_words": round(per_100, 2),
    }


class Embedder:
    def __init__(self) -> None:
        self._model = None
        self._failed = False
        self._lock = threading.Lock()

    def _get(self):
        settings = get_settings()
        if not settings.embeddings_enabled or self._failed:
            return None
        with self._lock:
            if self._model is None and not self._failed:
                try:
                    import os

                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(model_name=settings.embedding_model, cache_dir=os.environ.get("FASTEMBED_CACHE_PATH"))
                except Exception:
                    log.exception("Embedding model unavailable; relevance checks are off")
                    self._failed = True
        return self._model

    @property
    def available(self) -> bool:
        return self._get() is not None

    def embed(self, texts: list[str]) -> np.ndarray | None:
        model = self._get()
        if model is None or not texts:
            return None
        vectors = np.array(list(model.embed(texts)), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.maximum(norms, 1e-8)


embedder = Embedder()


def _query(text: str) -> str:
    # bge models are trained with this instruction prefix for short queries
    return "Represent this sentence for searching relevant passages: " + text


def relevance_label(similarity: float) -> str:
    if similarity >= RELEVANT_THRESHOLD:
        return "on_topic"
    if similarity >= PARTLY_THRESHOLD:
        return "partly_on_topic"
    return "off_topic"


def relevance(question: str, answer: str) -> float | None:
    vectors = embedder.embed([_query(question), answer])
    if vectors is None:
        return None
    return float(vectors[0] @ vectors[1])


def coherence_metrics(question: str, bullets: tuple[str, ...] | list[str], transcript: str) -> dict:
    result: dict = {**linking_devices(transcript)}
    sentences = [s for s in _SENTENCE_SPLIT.split(transcript.strip()) if len(tokens(s)) >= 3]
    result["sentence_count"] = len(sentences)
    result["mean_sentence_words"] = round(sum(len(tokens(s)) for s in sentences) / len(sentences), 1) if sentences else 0.0

    if len(tokens(transcript)) < 5:
        result.update({"relevance_score": None, "relevance": None, "cue_card_coverage": []})
        return result

    texts = [_query(question), transcript] + [_query(b) for b in bullets] + sentences
    vectors = embedder.embed(texts)
    if vectors is None:
        result.update({"relevance_score": None, "relevance": None, "cue_card_coverage": []})
        return result

    q, a = vectors[0], vectors[1]
    score = float(q @ a)
    result["relevance_score"] = round(score, 3)
    result["relevance"] = relevance_label(score)

    coverage = []
    if bullets:
        bullet_vecs = vectors[2 : 2 + len(bullets)]
        sentence_vecs = vectors[2 + len(bullets) :]
        candidates = np.vstack([a[None, :], sentence_vecs]) if len(sentence_vecs) else a[None, :]
        for bullet, bv in zip(bullets, bullet_vecs):
            best = float(np.max(candidates @ bv))
            coverage.append({"point": bullet, "similarity": round(best, 3), "covered": best >= COVERED_THRESHOLD})
    result["cue_card_coverage"] = coverage
    return result
