"""AUGUS API."""

import logging
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, delete, select

from .analysis.retry import compare
from .config import get_settings
from .db import Attempt, PracticeSession, Retry, get_session, init_db
from .pipeline import analyse
from .questions import QUESTIONS, as_dict
from .speech.transcriber import transcriber

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("augus")

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="AUGUS API", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server."})


DB = Annotated[Session, Depends(get_session)]

# ---------------------------------------------------------------- helpers

_SIGNATURES = (
    (0, b"\x1a\x45\xdf\xa3", ".webm"),  # WebM / Matroska (Chrome, Firefox, Edge)
    (0, b"OggS", ".ogg"),
    (0, b"RIFF", ".wav"),
    (4, b"ftyp", ".m4a"),  # MP4 / M4A (Safari)
    (0, b"ID3", ".mp3"),
)


def _sniff_audio(head: bytes) -> str | None:
    for offset, magic, ext in _SIGNATURES:
        if head[offset : offset + len(magic)] == magic:
            return ext
    return None


async def _save_upload(upload: UploadFile) -> Path:
    limit = settings.max_upload_mb * 1024 * 1024
    data = bytearray()
    while chunk := await upload.read(1024 * 1024):
        data.extend(chunk)
        if len(data) > limit:
            raise HTTPException(413, f"Recording is larger than {settings.max_upload_mb} MB.")
    if len(data) < 1000:
        raise HTTPException(400, "The recording is empty. Check that your microphone is working.")
    ext = _sniff_audio(bytes(data[:16]))
    if ext is None:
        raise HTTPException(415, "Unsupported audio format.")
    path = settings.audio_dir / f"{uuid4().hex}{ext}"
    path.write_bytes(data)
    return path


def _summary(a: Attempt) -> dict:
    return {
        "id": a.id,
        "session_id": a.session_id,
        "created_at": a.created_at.isoformat(),
        "part": a.part,
        "question_text": a.question_text,
        "duration_s": a.duration_s,
        "word_count": a.metrics.get("word_count", 0),
        "bands": {k: (v["mid"] if isinstance(v, dict) else None) for k, v in a.bands.items() if k in ("fluency", "lexical", "grammar", "pronunciation", "overall")},
        "feedback_status": a.feedback_status,
    }


def _full(a: Attempt) -> dict:
    question = QUESTIONS.get(a.question_id)
    return {
        **_summary(a),
        "question": as_dict(question) if question else None,
        "transcript": a.transcript,
        "words": a.words,
        "metrics": a.metrics,
        "bands": a.bands,
        "feedback": a.feedback,
    }


# ---------------------------------------------------------------- routes


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "speech_model": {"name": settings.whisper_model, "loaded": transcriber.loaded, "error": transcriber.load_error},
        "feedback": {"enabled": settings.feedback_enabled, "model": settings.gemini_model if settings.feedback_enabled else None},
    }


@app.get("/api/questions")
def list_questions(part: int | None = Query(None, ge=1, le=3), follow_up_of: str | None = None) -> list[dict]:
    items = QUESTIONS.values()
    if part:
        items = [q for q in items if q.part == part]
    if follow_up_of:
        items = [q for q in items if q.follow_up_of == follow_up_of]
    return [as_dict(q) for q in items]


class SessionIn(BaseModel):
    kind: str = Field(pattern="^(mock|daily)$")


@app.post("/api/sessions", status_code=201)
def create_session(body: SessionIn, db: DB) -> dict:
    session = PracticeSession(kind=body.kind)
    db.add(session)
    db.commit()
    return {"id": session.id, "kind": session.kind, "created_at": session.created_at.isoformat()}


@app.get("/api/sessions/{session_id}")
def get_practice_session(session_id: str, db: DB) -> dict:
    session = db.get(PracticeSession, session_id)
    if not session:
        raise HTTPException(404, "Session not found.")
    attempts = db.exec(select(Attempt).where(Attempt.session_id == session_id).order_by(Attempt.created_at)).all()
    overall = {}
    for criterion in ("fluency", "lexical", "grammar", "pronunciation"):
        mids = [a.bands[criterion]["mid"] for a in attempts if a.bands.get(criterion)]
        overall[criterion] = round(sum(mids) * 2 / len(mids)) / 2 if mids else None
    return {
        "id": session.id,
        "kind": session.kind,
        "created_at": session.created_at.isoformat(),
        "attempts": [_summary(a) for a in attempts],
        "bands": overall,
    }


@app.post("/api/attempts", status_code=201)
async def create_attempt(
    db: DB,
    audio: UploadFile = File(...),
    question_id: str = Form(..., max_length=40),
    session_id: str | None = Form(None, max_length=40),
) -> dict:
    question = QUESTIONS.get(question_id)
    if not question:
        raise HTTPException(400, "Unknown question.")
    if session_id and not db.get(PracticeSession, session_id):
        raise HTTPException(400, "Unknown session.")
    path = await _save_upload(audio)
    try:
        from starlette.concurrency import run_in_threadpool

        result = await run_in_threadpool(analyse, path, question)
    except Exception:
        path.unlink(missing_ok=True)
        log.exception("Analysis failed")
        raise HTTPException(503, "Could not analyse the recording. Check that the speech model is available and try again.")

    attempt = Attempt(
        session_id=session_id,
        part=question.part,
        question_id=question.id,
        question_text=question.text,
        audio_file=path.name,
        **result,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _full(attempt)


@app.get("/api/attempts")
def list_attempts(db: DB, limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    attempts = db.exec(select(Attempt).order_by(Attempt.created_at.desc()).limit(limit)).all()
    return [_summary(a) for a in attempts]


def _get_attempt(db: Session, attempt_id: str) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    if not attempt:
        raise HTTPException(404, "Answer not found.")
    return attempt


@app.get("/api/attempts/{attempt_id}")
def get_attempt(attempt_id: str, db: DB) -> dict:
    return _full(_get_attempt(db, attempt_id))


@app.get("/api/attempts/{attempt_id}/audio")
def get_audio(attempt_id: str, db: DB):
    attempt = _get_attempt(db, attempt_id)
    path = (settings.audio_dir / attempt.audio_file).resolve()
    if path.parent != settings.audio_dir.resolve() or not path.exists():
        raise HTTPException(404, "Recording not found.")
    media = {".webm": "audio/webm", ".ogg": "audio/ogg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".mp3": "audio/mpeg"}
    return FileResponse(path, media_type=media.get(path.suffix, "application/octet-stream"))


@app.delete("/api/attempts/{attempt_id}", status_code=204)
def delete_attempt(attempt_id: str, db: DB) -> None:
    attempt = _get_attempt(db, attempt_id)
    (settings.audio_dir / attempt.audio_file).unlink(missing_ok=True)
    db.exec(delete(Retry).where(Retry.attempt_id == attempt_id))
    db.delete(attempt)
    db.commit()


@app.post("/api/attempts/{attempt_id}/retry")
async def retry_sentence(
    attempt_id: str,
    db: DB,
    audio: UploadFile = File(...),
    target: str = Form(..., min_length=2, max_length=500),
    must_include: str | None = Form(None, max_length=200),
) -> dict:
    _get_attempt(db, attempt_id)
    path = await _save_upload(audio)
    try:
        from starlette.concurrency import run_in_threadpool

        heard = (await run_in_threadpool(transcriber.transcribe, path)).text
    except Exception:
        log.exception("Retry transcription failed")
        raise HTTPException(503, "Could not analyse the recording. Try again.")
    finally:
        path.unlink(missing_ok=True)
    result = compare(target, heard, must_include)
    db.add(Retry(attempt_id=attempt_id, target=target, heard=heard, result=result))
    db.commit()
    return {"heard": heard, **result}


@app.get("/api/progress")
def progress(db: DB) -> dict:
    attempts = db.exec(select(Attempt).order_by(Attempt.created_at)).all()
    series = [
        {
            "id": a.id,
            "created_at": a.created_at.isoformat(),
            "part": a.part,
            **{c: (a.bands[c]["mid"] if a.bands.get(c) else None) for c in ("fluency", "lexical", "grammar", "pronunciation")},
            "speech_rate_wpm": a.metrics.get("speech_rate_wpm"),
            "fillers_per_min": a.metrics.get("fillers_per_min"),
            "long_pause_count": a.metrics.get("long_pause_count"),
            "lexical_diversity_mtld": a.metrics.get("lexical_diversity_mtld"),
        }
        for a in attempts
    ]
    recent = attempts[-20:]
    error_types = Counter(g["error_type"] for a in recent if a.feedback for g in a.feedback.get("grammar", []))
    days = sorted({a.created_at.date() for a in attempts}, reverse=True)
    streak, cursor = 0, date.today()
    if days and days[0] < cursor:
        cursor -= timedelta(days=1)
    for d in days:
        if d == cursor:
            streak += 1
            cursor -= timedelta(days=1)
        elif d < cursor:
            break
    retries = db.exec(select(Retry)).all()
    return {
        "series": series,
        "totals": {
            "answers": len(attempts),
            "minutes_spoken": round(sum(a.duration_s for a in attempts) / 60, 1),
            "practice_days": len(days),
            "streak_days": streak,
            "retries": len(retries),
            "retries_passed": sum(1 for r in retries if r.result.get("passed")),
        },
        "recurring_errors": [{"error_type": k, "count": v} for k, v in error_types.most_common(6)],
        "recurring_window": len(recent),
    }


@app.delete("/api/data", status_code=204)
def delete_all_data(db: DB) -> None:
    for attempt in db.exec(select(Attempt)).all():
        (settings.audio_dir / attempt.audio_file).unlink(missing_ok=True)
    db.exec(delete(Retry))
    db.exec(delete(Attempt))
    db.exec(delete(PracticeSession))
    db.commit()
