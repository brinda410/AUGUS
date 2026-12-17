"""Database models and session handling (SQLite by default; any SQLAlchemy URL works, e.g. PostgreSQL)."""

from datetime import datetime, timezone
from typing import Any, Iterator
from uuid import uuid4

from sqlalchemy import JSON, Column
from sqlmodel import Field, Session, SQLModel, create_engine

from .config import get_settings


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _id() -> str:
    return uuid4().hex


class PracticeSession(SQLModel, table=True):
    """A group of answers taken together, e.g. a full mock test."""

    id: str = Field(default_factory=_id, primary_key=True)
    kind: str  # "mock" | "single"
    created_at: datetime = Field(default_factory=_now, index=True)


class Attempt(SQLModel, table=True):
    """One spoken answer and everything measured about it."""

    id: str = Field(default_factory=_id, primary_key=True)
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


_engine = None


def get_engine():
    global _engine
    if _engine is None:
        url = get_settings().database_url
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engine = create_engine(url, connect_args=connect_args)
    return _engine


def init_db() -> None:
    SQLModel.metadata.create_all(get_engine())


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
