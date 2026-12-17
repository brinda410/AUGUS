"""Read-aloud practice API: graded passages, scored recordings, progress per level."""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from fsrs import Card
from pydantic import BaseModel, Field
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from .. import llm, observability
from ..analysis.prosody import prosody_metrics
from ..config import get_settings
from ..db import CustomPassage, ReadingAttempt, ReviewCard, VocabEntry, get_session
from ..learner import review
from ..reading import generate as writer
from ..reading.passages import LEVELS, PASSAGES, Passage, as_dict, ordered
from ..reading.scoring import score_reading
from ..security import CurrentUser, audit, rate_limit
from ..speech.transcriber import transcriber
from ..uploads import MEDIA_TYPES, save_upload

log = logging.getLogger("augus.reading")
router = APIRouter(prefix="/api/reading", tags=["reading"])
DB = Annotated[Session, Depends(get_session)]


def _analyse(path, passage):
    result = transcriber.transcribe(path)
    prosody = prosody_metrics(result.audio)
    scored = score_reading(passage, result.words, prosody)
    return result, prosody, scored


def _custom(c: CustomPassage) -> Passage:
    return Passage(c.id, c.level, c.title, c.focus, c.text)


def _passage(db: Session, user_id: str, passage_id: str) -> tuple[Passage | None, CustomPassage | None]:
    if passage_id in PASSAGES:
        return PASSAGES[passage_id], None
    c = db.get(CustomPassage, passage_id)
    if c and c.user_id == user_id:
        return _custom(c), c
    return None, None


def _custom_dict(c: CustomPassage) -> dict:
    return {**as_dict(_custom(c)), "custom": True, "kind": c.kind, "request": c.request, "source": c.source, "created_at": c.created_at.isoformat()}


def _summary(a: ReadingAttempt, db: Session | None = None) -> dict:
    p = PASSAGES.get(a.passage_id)
    if p is None and db is not None:
        c = db.get(CustomPassage, a.passage_id)
        p = _custom(c) if c else None
    return {
        "id": a.id, "created_at": a.created_at.isoformat(), "passage_id": a.passage_id, "level": a.level,
        "title": p.title if p else a.passage_id, "overall": a.result.get("overall"), "accuracy": a.result.get("accuracy"),
        "wcpm": a.result.get("wcpm"), "duration_s": a.duration_s, "has_audio": bool(a.audio_file),
    }


def _get(db: Session, user, attempt_id: str) -> ReadingAttempt:
    a = db.get(ReadingAttempt, attempt_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Reading not found.")
    return a


@router.get("/passages")
def passages(db: DB, user: CurrentUser) -> dict:
    attempts = db.exec(select(ReadingAttempt).where(ReadingAttempt.user_id == user.id)).all()
    best: dict[str, int] = {}
    count: dict[str, int] = {}
    for a in attempts:
        best[a.passage_id] = max(best.get(a.passage_id, 0), a.result.get("overall", 0))
        count[a.passage_id] = count.get(a.passage_id, 0) + 1
    items = [{**as_dict(p), "best": best.get(p.id), "attempts": count.get(p.id, 0)} for p in ordered()]
    customs = db.exec(select(CustomPassage).where(CustomPassage.user_id == user.id).order_by(CustomPassage.created_at.desc())).all()
    mine = [{**_custom_dict(c), "best": best.get(c.id), "attempts": count.get(c.id, 0)} for c in customs]
    # recommend the first passage not yet read well (>= 85), in level order
    recommended = next((i["id"] for i in items if (i["best"] or 0) < 85), items[-1]["id"])
    levels = [{"key": k, **v} for k, v in sorted(LEVELS.items(), key=lambda kv: kv[1]["order"])]
    return {"levels": levels, "passages": items, "custom": mine, "recommended": recommended,
            "suggested_level": _suggested_level(items), "writer": "gemini" if llm.enabled() else "library"}


def _suggested_level(items: list[dict]) -> str:
    """The lowest level whose passages are not yet all read with a score of 85 or more."""
    for key, _ in sorted(LEVELS.items(), key=lambda kv: kv[1]["order"]):
        if any((i["best"] or 0) < 85 for i in items if i["level"] == key):
            return key
    return "advanced"


class WriteRequest(BaseModel):
    request: str = Field(min_length=2, max_length=200)
    level: str | None = Field(default=None, pattern="^(beginner|intermediate|upper|advanced)$")
    use_my_words: bool = True


@router.post("/generate", status_code=201, dependencies=[rate_limit("agent")])
async def write_passage(body: WriteRequest, request: Request, db: DB, user: CurrentUser) -> dict:
    """Write a passage on any topic or genre ("a poem about the monsoon") at the learner's level."""
    level = body.level or passages(db, user)["suggested_level"]
    words: list[str] = []
    if body.use_my_words:
        recent = db.exec(select(VocabEntry).where(VocabEntry.user_id == user.id).order_by(VocabEntry.assigned_on.desc()).limit(8)).all()
        words = [e.word for e in recent]
    out = await run_in_threadpool(writer.generate, body.request.strip(), level, words)
    c = CustomPassage(user_id=user.id, request=body.request.strip(), kind=out["kind"], level=out["level"],
                      title=out["title"], focus=out["focus"], text=out["text"], source=out["source"])
    db.add(c)
    audit(db, "passage_written", request, user.id, detail=out["source"])
    db.commit()
    db.refresh(c)
    return _custom_dict(c)


@router.delete("/passages/{passage_id}", status_code=204)
def delete_passage(passage_id: str, db: DB, user: CurrentUser) -> None:
    _, c = _passage(db, user.id, passage_id)
    if not c:
        raise HTTPException(404, "Passage not found.")
    db.delete(c)
    db.commit()


@router.post("/attempts", status_code=201, dependencies=[rate_limit("analysis")])
async def create(db: DB, user: CurrentUser, audio: UploadFile = File(...), passage_id: str = Form(..., max_length=40)) -> dict:
    passage, _ = _passage(db, user.id, passage_id)
    if not passage:
        raise HTTPException(400, "Unknown passage.")
    path = await save_upload(audio)
    try:
        result, prosody, scored = await run_in_threadpool(_analyse, path, passage)
        observability.ANALYSES.labels("ok").inc()
    except Exception:
        path.unlink(missing_ok=True)
        observability.ANALYSES.labels("error").inc()
        log.exception("Reading analysis failed")
        raise HTTPException(503, "Could not analyse the recording. Try again.") from None
    attempt = ReadingAttempt(
        user_id=user.id, passage_id=passage.id, level=passage.level, audio_file=path.name, duration_s=result.duration_s,
        transcript=result.text, result=scored, prosody=prosody,
    )
    db.add(attempt)
    db.flush()
    # misread and unclear words become pronunciation review cards
    cards = []
    for w in [m["word"] for m in scored["misread"]][:2] + scored["unclear"][:1]:
        if len(w) > 3:
            card = ReviewCard(
                user_id=user.id, kind="pronunciation", skill="clarity", front=w,
                back=f"Say “{w}” slowly, then read its sentence from “{passage.title}” again.",
                note="You misread or blurred this word while reading aloud.", source_attempt_id=None,
            )
            card.fsrs = Card().to_dict()
            card.due = datetime.now(UTC)
            cards.append(card)
    added = review.add_cards(db, cards)
    db.commit()
    db.refresh(attempt)
    return {**_summary(attempt, db), **_detail(attempt, db), "cards_added": added}


def _detail(a: ReadingAttempt, db: Session) -> dict:
    p, c = _passage(db, a.user_id, a.passage_id)
    return {"passage": (_custom_dict(c) if c else as_dict(p)) if p else None, "transcript": a.transcript, "result": a.result, "prosody": a.prosody}


@router.get("/attempts")
def list_attempts(db: DB, user: CurrentUser, passage_id: str | None = Query(None, max_length=40), limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    q = select(ReadingAttempt).where(ReadingAttempt.user_id == user.id)
    if passage_id:
        q = q.where(ReadingAttempt.passage_id == passage_id)
    return [_summary(a, db) for a in db.exec(q.order_by(ReadingAttempt.created_at.desc()).limit(limit)).all()]


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: str, db: DB, user: CurrentUser) -> dict:
    a = _get(db, user, attempt_id)
    return {**_summary(a, db), **_detail(a, db)}


@router.get("/attempts/{attempt_id}/audio")
def get_audio(attempt_id: str, db: DB, user: CurrentUser):
    a = _get(db, user, attempt_id)
    audio_dir = get_settings().audio_dir.resolve()
    path = (audio_dir / a.audio_file).resolve() if a.audio_file else None
    if not path or path.parent != audio_dir or not path.exists():
        raise HTTPException(404, "Recording not found.")
    return FileResponse(path, media_type=MEDIA_TYPES.get(path.suffix, "application/octet-stream"), headers={"Cache-Control": "private, no-store"})


@router.delete("/attempts/{attempt_id}", status_code=204)
def delete_attempt(attempt_id: str, request: Request, db: DB, user: CurrentUser) -> None:
    a = _get(db, user, attempt_id)
    if a.audio_file:
        (get_settings().audio_dir / a.audio_file).unlink(missing_ok=True)
    db.delete(a)
    audit(db, "reading_deleted", request, user.id)
    db.commit()
