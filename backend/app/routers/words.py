"""Daily words API: five new words a day, sentence practice, dictionary, progress."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fsrs import Card
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from .. import vocab
from ..db import ReviewCard, VocabEntry, WordEntry, get_session
from ..learner import review
from ..security import CurrentUser, rate_limit

router = APIRouter(prefix="/api/words", tags=["words"])
DB = Annotated[Session, Depends(get_session)]


def _data(db: Session, word: str) -> dict:
    """The word's details: the curated bank first, then words written later (Gemini or dictionary)."""
    if word in vocab.bank():
        return vocab.bank()[word]
    w = db.get(WordEntry, word)
    if w:
        return {"word": w.word, "pos": w.pos, "level": w.level, "definition": w.definition, "collocations": w.collocations,
                "examples": w.examples, "ipa_uk": w.ipa_uk, "source": w.source}
    return {"word": word, "level": "other", "definition": "", "collocations": [], "examples": []}


def _entries(db: Session, user_id: str) -> list[VocabEntry]:
    return list(db.exec(select(VocabEntry).where(VocabEntry.user_id == user_id)).all())


def _stats(entries: list[VocabEntry], today: str, db: Session) -> dict:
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
        level = _data(db, e.word).get("level", "other")
        by_level[level] = by_level.get(level, 0) + 1
    week = [(date.fromisoformat(today) - timedelta(days=i)) for i in range(6, -1, -1)]
    return {
        "learnt": len(learnt),
        "learnt_today": sum(1 for e in learnt if e.learnt_at and e.learnt_at.date().isoformat() == today),
        "streak_days": streak,
        "bank_size": len(vocab.bank()) + len(db.exec(select(WordEntry.word)).all()),
        "level": _level(entries),
        "by_level": by_level,
        "last_7_days": [{"date": d.isoformat(), "learnt": sum(1 for e in learnt if e.learnt_at and e.learnt_at.date() == d)} for d in week],
    }


def _level(entries: list[VocabEntry]) -> str:
    learnt = [e for e in entries if e.status == "learnt"]
    mean_attempts = sum(e.attempts for e in learnt) / len(learnt) if learnt else 1.0
    return vocab.target_level(len(learnt), mean_attempts)


def _view(e: VocabEntry, db: Session) -> dict:
    return {**_data(db, e.word), "status": e.status, "sentence": e.sentence, "attempts": e.attempts,
            "assigned_on": e.assigned_on, "learnt_at": e.learnt_at.isoformat() if e.learnt_at else None}


def _assign(db: Session, user_id: str, entries: list[VocabEntry], today: str, count: int = vocab.DAILY_COUNT) -> list[VocabEntry]:
    seen = {e.word for e in entries}
    picked = vocab.pick_daily(seen, f"{user_id}:{today}:{len(seen)}", count)
    if len(picked) < count:  # the curated bank is used up: stored words first, then write new ones
        level = _level(entries)
        stored = db.exec(select(WordEntry).where(WordEntry.level == level)).all()
        picked += [w.word for w in stored if w.word not in seen][: count - len(picked)]
        if len(picked) < count:
            taken = seen | set(vocab.bank()) | set(db.exec(select(WordEntry.word)).all())
            need = count - len(picked)
            fresh = vocab.write_words(level, taken, need) or vocab.dictionary_words(level, taken, need)
            for w in fresh:
                db.add(WordEntry(**{k: w[k] for k in ("word", "level", "pos", "definition", "collocations", "examples", "ipa_uk", "source")}))
                picked.append(w["word"])
    new = [VocabEntry(user_id=user_id, word=w, assigned_on=today) for w in picked]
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
    return {"date": today, "words": [_view(e, db) for e in todays], "stats": _stats(entries, today, db), "more_available": True,
            "writer": "gemini" if vocab.llm.enabled() else "dictionary"}


@router.post("/more")
def more_words(db: DB, user: CurrentUser) -> dict:
    """Five extra words once today's are all learnt."""
    today = datetime.now(UTC).date().isoformat()
    entries = _entries(db, user.id)
    if any(e.assigned_on == today and e.status != "learnt" for e in entries):
        raise HTTPException(409, "Learn today's words first.")
    if not _assign(db, user.id, entries, today):
        raise HTTPException(503, "Could not find new words right now. Check the internet connection and try again.")
    return today_words(db, user)


class Practice(BaseModel):
    sentence: str = Field(min_length=1, max_length=400)


@router.post("/{word}/practice", dependencies=[rate_limit("agent")])
def practice(word: str, body: Practice, db: DB, user: CurrentUser) -> dict:
    entry = db.exec(select(VocabEntry).where(VocabEntry.user_id == user.id, VocabEntry.word == word)).first()
    if not entry:
        raise HTTPException(404, "That word is not on your list.")
    data = _data(db, entry.word)
    check = vocab.check_sentence(data, body.sentence)
    entry.attempts += 1
    if check["ok"]:
        entry.sentence = body.sentence.strip()
        if entry.status != "learnt":
            entry.status = "learnt"
            entry.learnt_at = datetime.now(UTC)
            card = ReviewCard(
                user_id=user.id, kind="vocabulary", skill="less_common", front=f"Use “{entry.word}” in a sentence",
                back=f"{data['definition']}." + (f" e.g. {data['examples'][0]}" if data.get("examples") else ""), note=f"Your sentence: {entry.sentence}",
            )
            card.fsrs = Card().to_dict()
            card.due = datetime.now(UTC) + timedelta(days=1)
            review.add_cards(db, [card])
    db.add(entry)
    db.commit()
    today = datetime.now(UTC).date().isoformat()
    return {"check": check, "word": _view(entry, db), "stats": _stats(_entries(db, user.id), today, db)}


@router.get("/learnt")
def learnt(db: DB, user: CurrentUser) -> list[dict]:
    entries = [e for e in _entries(db, user.id) if e.status == "learnt"]
    entries.sort(key=lambda e: e.learnt_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    return [_view(e, db) for e in entries]


@router.get("/lookup", dependencies=[rate_limit("agent")])
async def lookup(db: DB, user: CurrentUser, q: str = Query(..., min_length=1, max_length=40)) -> dict:
    term = q.strip().lower()
    known = _data(db, term) if (term in vocab.bank() or db.get(WordEntry, term)) else None
    result = await run_in_threadpool(vocab.lookup, term, known)
    if not result:
        raise HTTPException(404, f"No dictionary entry found for “{q}”.")
    mine = db.exec(select(VocabEntry).where(VocabEntry.user_id == user.id, VocabEntry.word == term)).first()
    return {**result, "on_my_list": bool(mine), "status": mine.status if mine else None}


@router.post("/{word}/add", status_code=201)
async def add_word(word: str, db: DB, user: CurrentUser) -> dict:
    """Put a looked-up word on today's list so it can be practised and learnt."""
    term = word.strip().lower()
    if db.exec(select(VocabEntry).where(VocabEntry.user_id == user.id, VocabEntry.word == term)).first():
        raise HTTPException(409, "That word is already on your list.")
    if term not in vocab.bank() and not db.get(WordEntry, term):
        info = await run_in_threadpool(vocab.lookup, term)
        if not info or not info["meanings"]:
            raise HTTPException(404, "No dictionary entry found for that word.")
        m = info["meanings"]
        examples = [x["example"] for x in m if x.get("example") and vocab.uses_word(x["example"], term)][:2]
        db.add(WordEntry(word=term, level="other", pos=m[0]["pos"], definition=m[0]["definition"][:200], examples=examples,
                         ipa_uk=info.get("ipa_uk") or "", source="dictionary"))
    entry = VocabEntry(user_id=user.id, word=term, assigned_on=datetime.now(UTC).date().isoformat())
    db.add(entry)
    db.commit()
    return _view(entry, db)
