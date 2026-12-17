"""Database models and session handling (SQLite by default; any SQLAlchemy URL works, e.g. PostgreSQL).

Every learner-owned row carries `user_id`, and every query in the API filters on it,
so one account can never read or delete another account's recordings or results.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Column, inspect, text
from sqlmodel import Field, Session, SQLModel, create_engine

from .config import get_settings


def _now() -> datetime:
    return datetime.now(UTC)


def _id() -> str:
    return uuid4().hex


# ------------------------------------------------------------------ accounts


class User(SQLModel, table=True):
    id: str = Field(default_factory=_id, primary_key=True)
    email: str = Field(index=True, unique=True, max_length=254)
    name: str = Field(max_length=80)
    password_hash: str
    role: str = "learner"  # learner | admin
    is_demo: bool = False
    target_band: float = 7.0
    created_at: datetime = Field(default_factory=_now)
    failed_logins: int = 0
    locked_until: datetime | None = None
    # Training use of recordings is opt-in only (privacy by default)
    allow_training_use: bool = False


class AuthSession(SQLModel, table=True):
    """A signed-in browser. Only a SHA-256 hash of the cookie token is stored."""

    token_hash: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    csrf_token: str
    created_at: datetime = Field(default_factory=_now)
    expires_at: datetime
    user_agent: str = ""


class AuditEvent(SQLModel, table=True):
    """Security-relevant events: sign-ins, failures, deletions, password changes."""

    id: str = Field(default_factory=_id, primary_key=True)
    created_at: datetime = Field(default_factory=_now, index=True)
    user_id: str | None = Field(default=None, index=True)
    event: str
    ip: str = ""
    detail: str = ""


# ------------------------------------------------------------------ practice


class PracticeSession(SQLModel, table=True):
    """A group of answers taken together, e.g. a full mock test."""

    id: str = Field(default_factory=_id, primary_key=True)
    user_id: str | None = Field(default=None, foreign_key="user.id", index=True)
    kind: str  # "mock" | "daily"
    created_at: datetime = Field(default_factory=_now, index=True)
    state: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))  # examiner agent state


class Attempt(SQLModel, table=True):
    """One spoken answer and everything measured about it."""

    id: str = Field(default_factory=_id, primary_key=True)
    user_id: str | None = Field(default=None, foreign_key="user.id", index=True)
    session_id: str | None = Field(default=None, foreign_key="practicesession.id", index=True)
    created_at: datetime = Field(default_factory=_now, index=True)

    part: int  # IELTS Speaking part: 1, 2 or 3
    question_id: str
    question_text: str

    audio_file: str  # file name inside the audio directory
    duration_s: float

    transcript: str
    words: list[dict[str, Any]] = Field(sa_column=Column(JSON))
    metrics: dict[str, Any] = Field(sa_column=Column(JSON))
    bands: dict[str, Any] = Field(sa_column=Column(JSON))
    feedback: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    feedback_status: str  # "ok" | "disabled" | "failed" | "too_short"


class Retry(SQLModel, table=True):
    """A "say it again" attempt at one corrected sentence."""

    id: str = Field(default_factory=_id, primary_key=True)
    attempt_id: str = Field(foreign_key="attempt.id", index=True)
    created_at: datetime = Field(default_factory=_now)
    target: str
    heard: str
    result: dict[str, Any] = Field(sa_column=Column(JSON))


# ------------------------------------------------------------------ learner model


class ReviewCard(SQLModel, table=True):
    """A spaced-repetition card (FSRS) made from the learner's own mistakes and new words."""

    id: str = Field(default_factory=_id, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    kind: str  # "grammar" | "vocabulary" | "pronunciation"
    front: str  # what the learner said / the prompt
    back: str  # the corrected form / better word
    note: str = ""
    skill: str = ""
    source_attempt_id: str | None = None
    created_at: datetime = Field(default_factory=_now)
    due: datetime = Field(default_factory=_now, index=True)
    fsrs: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    reviews: int = 0
    lapses: int = 0


class SkillState(SQLModel, table=True):
    """Bayesian knowledge tracing state for one sub-skill of one learner."""

    id: str = Field(default_factory=_id, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    skill: str = Field(index=True)
    p_mastery: float
    observations: int = 0
    correct: int = 0
    updated_at: datetime = Field(default_factory=_now)


class ReadingAttempt(SQLModel, table=True):
    """One read-aloud recording of a graded passage, scored against the text."""

    id: str = Field(default_factory=_id, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=_now, index=True)
    passage_id: str = Field(index=True)
    level: str
    audio_file: str
    duration_s: float
    transcript: str
    result: dict[str, Any] = Field(sa_column=Column(JSON))
    prosody: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class VocabEntry(SQLModel, table=True):
    """A word on the learner's list: today's words, words being practised, and words learnt."""

    id: str = Field(default_factory=_id, primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    word: str = Field(index=True)
    assigned_on: str = Field(index=True)  # ISO date the word was given as a daily word
    status: str = "new"  # "new" | "learnt"
    sentence: str = ""  # the learner's own sentence using the word
    attempts: int = 0
    learnt_at: datetime | None = None



class CustomPassage(SQLModel, table=True):
    """A reading passage written on request ("a poem about the sea") for one learner."""

    id: str = Field(default_factory=lambda: "g-" + uuid4().hex[:12], primary_key=True)
    user_id: str = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(default_factory=_now, index=True)
    request: str
    kind: str  # poem, story, dialogue, article, speech, letter, description
    level: str
    title: str
    focus: str
    text: str
    source: str  # "gemini" or "library"


class WordEntry(SQLModel, table=True):
    """A daily word beyond the built-in bank: written by Gemini or taken from the dictionary. Shared by all learners."""

    word: str = Field(primary_key=True)
    created_at: datetime = Field(default_factory=_now)
    level: str
    pos: str = ""
    definition: str
    collocations: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    examples: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    ipa_uk: str = ""
    source: str = "gemini"

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        url = get_settings().database_url
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    return _engine


def reset_engine() -> None:
    global _engine
    _engine = None


def _upgrade_legacy_schema(engine) -> None:
    """Add columns introduced after Milestone 1 to an existing local database."""
    inspector = inspect(engine)
    additions = {
        "attempt": [("user_id", "VARCHAR")],
        "practicesession": [("user_id", "VARCHAR"), ("state", "JSON")],
    }
    with engine.begin() as conn:
        for table, columns in additions.items():
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, sql_type in columns:
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))


def init_db() -> None:
    engine = get_engine()
    _upgrade_legacy_schema(engine)
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
