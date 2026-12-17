"""Daily words API: five new words a day, sentence practice, dictionary, progress."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fsrs import Card
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from .. import vocab
from ..db import ReviewCard, VocabEntry, get_session
from ..learner import review
from ..security import CurrentUser, rate_limit

router = APIRouter(prefix="/api/words", tags=["words"])
DB = Annotated[Session, Depends(get_session)]


def _entries(db: Session, user_id: str) -> list[VocabEntry]:
    return list(db.exec(select(VocabEntry).where(VocabEntry.user_id == user_id)).all())


def _stats(entries: list[VocabEntry], today: str) -> dict:
    learnt = [e for e in entries if e.status == "learnt"]
    days = {e.learnt_at.date() for e in learnt if e.learnt_at}
    streak, d = 0, date.fromisoformat(today)
    if d not in days:
        d -= timedelta(days=1)  # today's words not done yet: the streak is still alive
    while d in days:
        streak += 1
        d -= timedelta(days=1)
    by_level: dict[str, int] = {}
    for e in learnt:
        level = vocab.bank().get(e.word, {}).get("level", "other")
        by_level[level] = by_level.get(level, 0) + 1
    week = [(date.fromisoformat(today) - timedelta(days=i)) for i in range(6, -1, -1)]
    return {
        "learnt": len(learnt),
        "learnt_today": sum(1 for e in learnt if e.learnt_at and e.learnt_at.date().isoformat() == today),
        "streak_days": streak,
        "bank_size": len(vocab.bank()),
        "by_level": by_level,
        "last_7_days": [{"date": d.isoformat(), "learnt": sum(1 for e in learnt if e.learnt_at and e.learnt_at.date() == d)} for d in week],
    }


def _view(e: VocabEntry) -> dict:
    return {**vocab.bank().get(e.word, {"word": e.word}), "status": e.status, "sentence": e.sentence, "attempts": e.attempts,
            "assigned_on": e.assigned_on, "learnt_at": e.learnt_at.isoformat() if e.learnt_at else None}


def _assign(db: Session, user_id: str, entries: list[VocabEntry], today: str, count: int = vocab.DAILY_COUNT) -> list[VocabEntry]:
    seen = {e.word for e in entries}
    new = [VocabEntry(user_id=user_id, word=w, assigned_on=today) for w in vocab.pick_daily(seen, f"{user_id}:{today}:{len(seen)}", count)]
    for e in new:
        db.add(e)
    db.commit()
    return new


@router.get("/today")
def today_words(db: DB, user: CurrentUser) -> dict:
    today = datetime.now(UTC).date().isoformat()
    entries = _entries(db, user.id)
    todays = [e for e in entries if e.assigned_on == today]
    if not todays:
        todays = _assign(db, user.id, entries, today)
        entries += todays
    remaining = len(vocab.bank()) - len(entries)
    return {"date": today, "words": [_view(e) for e in todays], "stats": _stats(entries, today), "more_available": remaining > 0}


@router.post("/more")
def more_words(db: DB, user: CurrentUser) -> dict:
    """Five extra words once today's are all learnt."""
    today = datetime.now(UTC).date().isoformat()
    entries = _entries(db, user.id)
    if any(e.assigned_on == today and e.status != "learnt" for e in entries):
        raise HTTPException(409, "Learn today's words first.")
    if not _assign(db, user.id, entries, today):
        raise HTTPException(409, "You have learnt every word in the bank. Look words up in the dictionary instead.")
    return today_words(db, user)


class Practice(BaseModel):
    sentence: str = Field(min_length=1, max_length=400)


@router.post("/{word}/practice", dependencies=[rate_limit("agent")])
def practice(word: str, body: Practice, db: DB, user: CurrentUser) -> dict:
    entry = db.exec(select(VocabEntry).where(VocabEntry.user_id == user.id, VocabEntry.word == word)).first()
    if not entry:
        raise HTTPException(404, "That word is not on your list.")
    data = vocab.bank()[entry.word]
    check = vocab.check_sentence(data, body.sentence)
    entry.attempts += 1
    if check["ok"]:
        entry.sentence = body.sentence.strip()
        if entry.status != "learnt":
            entry.status = "learnt"
            entry.learnt_at = datetime.now(UTC)
            card = ReviewCard(
                user_id=user.id, kind="vocabulary", skill="less_common", front=f"Use “{entry.word}” in a sentence",
                back=f"{data['definition']}. e.g. {data['examples'][0]}", note=f"Your sentence: {entry.sentence}",
            )
            card.fsrs = Card().to_dict()
            card.due = datetime.now(UTC) + timedelta(days=1)
            review.add_cards(db, [card])
    db.add(entry)
    db.commit()
    today = datetime.now(UTC).date().isoformat()
    return {"check": check, "word": _view(entry), "stats": _stats(_entries(db, user.id), today)}


@router.get("/learnt")
def learnt(db: DB, user: CurrentUser) -> list[dict]:
    entries = [e for e in _entries(db, user.id) if e.status == "learnt"]
    entries.sort(key=lambda e: e.learnt_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    return [_view(e) for e in entries]


@router.get("/lookup", dependencies=[rate_limit("agent")])
async def lookup(user: CurrentUser, q: str = Query(..., min_length=1, max_length=40)) -> dict:
    result = await run_in_threadpool(vocab.lookup, q)
    if not result:
        raise HTTPException(404, f"No dictionary entry found for “{q}”.")
    return result
