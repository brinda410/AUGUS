"""One place for structured Gemini calls. Every caller has an offline fallback, so the app works without a key."""

import logging
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .config import get_settings

log = logging.getLogger("augus.llm")
T = TypeVar("T", bound=BaseModel)

BRITISH_STYLE = (
    "Write in natural, polished, error-free British English: British spelling (colour, organise, centre, travelled), "
    "British vocabulary (flat, holiday, autumn, lorry, queue, mobile phone) and British punctuation. "
    "Every sentence must be grammatically perfect and sound like a skilled native writer, never like a textbook translation."
)


def enabled() -> bool:
    return get_settings().feedback_enabled


def generate(prompt: str, schema: type[T]) -> T | None:
    """Return the model's answer parsed into `schema`, or None (no key, network error, quota, bad output)."""
    settings = get_settings()
    if not settings.feedback_enabled:
        return None
    from google import genai
    from google.genai import types

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema, temperature=0.9),
        )
        return schema.model_validate_json(response.text or "")
    except ValidationError:
        log.warning("Gemini answer did not match %s", schema.__name__)
    except Exception as exc:  # noqa: BLE001 - network, quota, invalid key: generation is optional
        log.warning("Gemini request failed: %s", type(exc).__name__)
    return None
