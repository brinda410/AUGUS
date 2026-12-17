"""Language feedback from the Gemini API, with an evidence check.

The model receives the verbatim transcript and the measured metrics, and returns
grammar corrections, vocabulary suggestions, coherence notes and a rewrite of the
answer one band higher. Every item that quotes the speaker is kept only if the
quoted words really appear in the transcript, so feedback can never point at
something the speaker did not say.
"""

import json
import logging
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from ..config import get_settings
from .text import contains_phrase

log = logging.getLogger(__name__)

Criterion = Literal["fluency", "lexical", "grammar", "pronunciation"]


class GrammarIssue(BaseModel):
    quote: str = Field(description="Exact words from the transcript that contain the error")
    correction: str = Field(description="The corrected version of the quoted words")
    corrected_sentence: str = Field(description="The full sentence containing the error, corrected")
    error_type: Literal[
        "verb_tense", "subject_verb_agreement", "article", "preposition", "plural", "word_order",
        "word_form", "pronoun", "missing_word", "extra_word", "conditional", "other",
    ]
    explanation: str = Field(description="One short sentence explaining the rule")


class VocabSuggestion(BaseModel):
    quote: str = Field(description="Exact words from the transcript")
    better: str = Field(description="A more precise or more natural alternative")
    why: str


class RewriteChange(BaseModel):
    original: str
    improved: str
    criterion: Criterion
    why: str


class Coherence(BaseModel):
    relevance: Literal["on_topic", "partly_on_topic", "off_topic"]
    linking_words_used: list[str]
    notes: list[str] = Field(description="At most three observations about organisation and development of ideas")


class Tip(BaseModel):
    criterion: Criterion
    tip: str


class Feedback(BaseModel):
    grammar: list[GrammarIssue]
    vocabulary: list[VocabSuggestion]
    coherence: Coherence
    rewrite: str = Field(description="The same answer and ideas, rewritten about one band higher, as spoken English")
    rewrite_changes: list[RewriteChange]
    tips: list[Tip] = Field(description="Up to three specific next steps")


PROMPT = """You are an experienced IELTS Speaking examiner and English teacher.
Analyse the candidate's spoken answer below. The transcript is verbatim speech-recognition
output, so it includes fillers (um, uh) and false starts: do not treat those as grammar errors.

IELTS Speaking part: {part}
Question: {question}
Estimated current level from measurements: {level_hint}

Measured delivery metrics (already computed, do not recalculate):
{metrics}

Transcript:
\"\"\"{transcript}\"\"\"

Rules:
- Every "quote" must be copied exactly from the transcript.
- Report real grammar errors only, at most 8, most important first.
- Vocabulary suggestions: at most 5, only where a better word or collocation clearly helps.
- The rewrite keeps the candidate's own ideas and personal details; it improves language, linking
  and development, and stays natural for speech (no written-essay phrasing). Aim for one band
  above the current level, not band 9.
- rewrite_changes lists the 3 to 6 most instructive changes.
- Be specific and encouraging; no generic advice.
Return JSON matching the schema."""


def _filter_by_evidence(feedback: Feedback, transcript: str) -> tuple[Feedback, int]:
    grammar = [g for g in feedback.grammar if contains_phrase(transcript, g.quote)]
    vocab = [v for v in feedback.vocabulary if contains_phrase(transcript, v.quote)]
    dropped = (len(feedback.grammar) - len(grammar)) + (len(feedback.vocabulary) - len(vocab))
    return feedback.model_copy(update={"grammar": grammar, "vocabulary": vocab}), dropped


def generate_feedback(*, part: int, question: str, transcript: str, metrics: dict, level_hint: str) -> dict:
    """Return {"status": "ok"|"disabled"|"failed", "feedback": {...}|None, "dropped_unverified": int}."""
    settings = get_settings()
    if not settings.feedback_enabled:
        return {"status": "disabled", "feedback": None, "dropped_unverified": 0}

    from google import genai
    from google.genai import types

    compact_metrics = {k: v for k, v in metrics.items() if not isinstance(v, list)}
    prompt = PROMPT.format(
        part=part,
        question=question,
        level_hint=level_hint,
        metrics=json.dumps(compact_metrics, indent=1),
        transcript=transcript,
    )
    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=Feedback,
            ),
        )
        parsed = Feedback.model_validate_json(response.text)
    except ValidationError:
        log.warning("Feedback response did not match the schema")
        return {"status": "failed", "feedback": None, "dropped_unverified": 0}
    except Exception as exc:  # noqa: BLE001 - network, quota, invalid key: feedback is optional
        log.warning("Feedback request failed: %s", type(exc).__name__)
        return {"status": "failed", "feedback": None, "dropped_unverified": 0}

    verified, dropped = _filter_by_evidence(parsed, transcript)
    return {"status": "ok", "feedback": verified.model_dump(), "dropped_unverified": dropped}
