"""AUGUS API."""

import logging
import secrets
from collections import Counter
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import uuid4

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlmodel import Session, col, delete, func, select
from starlette.concurrency import run_in_threadpool

from . import observability
from .agents import examiner
from .analysis.bands import cefr_from_band
from .analysis.retry import compare
from .config import get_settings
from .db import (
    Attempt,
    AuditEvent,
    AuthSession,
    CustomPassage,
    PracticeSession,
    ReadingAttempt,
    Retry,
    ReviewCard,
    SkillState,
    User,
    VocabEntry,
    get_engine,
    get_session,
    init_db,
)
from .learner import coach, review, skills
from .pipeline import analyse
from .questions import QUESTIONS, Question, as_dict
from .routers import reading as reading_routes
from .routers import recordings as recordings_routes
from .routers import words as words_routes
from .security import (
    CurrentUser,
    audit,
    burn_time_for_unknown_user,
    client_ip,
    end_all_sessions,
    end_session,
    hash_password,
    is_locked,
    optional_user,
    password_problem,
    rate_limit,
    register_failure,
    register_success,
    require_admin,
    start_session,
    verify_password,
)
from .speech.transcriber import transcriber
from .uploads import save_upload

settings = get_settings()
observability.configure_logging(json_logs=settings.environment == "production")
log = logging.getLogger("augus")


def _housekeeping() -> None:
    """Delete recordings past the retention period and expired demo accounts."""
    with Session(get_engine()) as db:
        now = datetime.now(UTC)
        if settings.audio_retention_days:
            cutoff = now - timedelta(days=settings.audio_retention_days)
            for a in db.exec(select(Attempt).where(Attempt.created_at < cutoff, Attempt.audio_file != "")).all():
                (settings.audio_dir / a.audio_file).unlink(missing_ok=True)
                a.audio_file = ""
                db.add(a)
            for r in db.exec(select(ReadingAttempt).where(ReadingAttempt.created_at < cutoff, ReadingAttempt.audio_file != "")).all():
                (settings.audio_dir / r.audio_file).unlink(missing_ok=True)
                r.audio_file = ""
                db.add(r)
        for demo in db.exec(select(User).where(col(User.is_demo).is_(True), User.created_at < now - timedelta(days=1))).all():
            _delete_user_data(db, demo.id, delete_account=True)
        db.commit()


def _warm_up() -> None:
    """Load the speech, embedding and pronunciation models before the first answer arrives."""
    from .analysis.coherence import embedder
    from .analysis.pronunciation import scorer

    for name, load in (("speech", transcriber._get_model), ("embeddings", lambda: embedder.available), ("pronunciation", lambda: scorer.available)):
        try:
            load()
            log.info("Warm-up: %s model ready", name)
        except Exception:
            log.exception("Warm-up: %s model failed to load", name)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    try:
        _housekeeping()
    except Exception:
        log.exception("Housekeeping failed")
    if settings.environment == "production":
        import threading

        threading.Thread(target=_warm_up, name="warm-up", daemon=True).start()
    yield


app = FastAPI(title="AUGUS API", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
app.include_router(reading_routes.router)
app.include_router(words_routes.router)
app.include_router(recordings_routes.router)

if settings.environment != "production":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

_APP_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self' data:; media-src 'self' blob: https://api.dictionaryapi.dev; connect-src 'self'; frame-ancestors 'none'; "
    "base-uri 'self'; form-action 'self'; object-src 'none'"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    verify = settings.origin_verify_secret
    if verify and request.url.path != "/api/health" and not secrets.compare_digest(request.headers.get("x-origin-verify", ""), verify):
        return JSONResponse(status_code=403, content={"detail": "Direct access is not allowed."})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=(), payment=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if settings.environment == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    path = request.url.path
    if path.startswith("/api/docs"):
        pass
    elif path.startswith("/api"):
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        response.headers.setdefault("Cache-Control", "no-store")
    else:
        response.headers["Content-Security-Policy"] = _APP_CSP
    return response


app.middleware("http")(observability.observe_request)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server."})


DB = Annotated[Session, Depends(get_session)]

# ---------------------------------------------------------------- helpers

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
        "has_audio": bool(a.audio_file),
    }


def _full(a: Attempt, question: Question | None = None) -> dict:
    question = question or QUESTIONS.get(a.question_id)
    return {
        **_summary(a),
        "question": as_dict(question) if question else None,
        "transcript": a.transcript,
        "words": a.words,
        "metrics": a.metrics,
        "bands": a.bands,
        "feedback": a.feedback,
    }


def _user_dict(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "name": u.name, "role": u.role, "is_demo": u.is_demo,
        "target_band": u.target_band, "allow_training_use": u.allow_training_use, "created_at": u.created_at.isoformat(),
    }


def _skill_states(db: Session, user_id: str) -> dict[str, float]:
    return {s.skill: s.p_mastery for s in db.exec(select(SkillState).where(SkillState.user_id == user_id)).all()}


def _update_learner(db: Session, user: User, attempt: Attempt) -> dict:
    obs = skills.observations(attempt.metrics, attempt.feedback, attempt.part)
    existing = {s.skill: s for s in db.exec(select(SkillState).where(SkillState.user_id == user.id)).all()}
    for key, correct in obs.items():
        state = existing.get(key) or SkillState(user_id=user.id, skill=key, p_mastery=skills.P_INIT)
        state.p_mastery = skills.bkt_update(state.p_mastery, correct)
        state.observations += 1
        state.correct += int(correct)
        state.updated_at = datetime.now(UTC)
        db.add(state)
    added = review.add_cards(db, review.cards_from_answer(user.id, attempt.id, attempt.metrics, attempt.feedback))
    return {"skills_observed": len(obs), "cards_added": added}


async def _analyse_and_store(db: Session, user: User, question: Question, audio: UploadFile, session_id: str | None) -> tuple[Attempt, dict]:
    path = await save_upload(audio)
    try:
        result = await run_in_threadpool(analyse, path, question)
        observability.ANALYSES.labels("ok").inc()
    except Exception:
        path.unlink(missing_ok=True)
        observability.ANALYSES.labels("error").inc()
        log.exception("Analysis failed")
        raise HTTPException(503, "Could not analyse the recording. Check that the speech model is available and try again.") from None
    attempt = Attempt(
        user_id=user.id, session_id=session_id, part=question.part, question_id=question.id,
        question_text=question.text, audio_file=path.name, **result,
    )
    db.add(attempt)
    db.flush()
    learner = _update_learner(db, user, attempt)
    db.commit()
    db.refresh(attempt)
    return attempt, learner


def _get_attempt(db: Session, user: User, attempt_id: str) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    if not attempt or attempt.user_id != user.id:
        raise HTTPException(404, "Answer not found.")
    return attempt


def _get_session(db: Session, user: User, session_id: str) -> PracticeSession:
    session = db.get(PracticeSession, session_id)
    if not session or session.user_id != user.id:
        raise HTTPException(404, "Session not found.")
    return session


def _delete_user_data(db: Session, user_id: str, delete_account: bool = False) -> None:
    attempts = db.exec(select(Attempt).where(Attempt.user_id == user_id)).all()
    ids = [a.id for a in attempts]
    for a in attempts:
        if a.audio_file:
            (settings.audio_dir / a.audio_file).unlink(missing_ok=True)
    if ids:
        db.exec(delete(Retry).where(Retry.attempt_id.in_(ids)))
    db.exec(delete(Attempt).where(Attempt.user_id == user_id))
    db.exec(delete(PracticeSession).where(PracticeSession.user_id == user_id))
    db.exec(delete(ReviewCard).where(ReviewCard.user_id == user_id))
    db.exec(delete(SkillState).where(SkillState.user_id == user_id))
    for r in db.exec(select(ReadingAttempt).where(ReadingAttempt.user_id == user_id)).all():
        if r.audio_file:
            (settings.audio_dir / r.audio_file).unlink(missing_ok=True)
    db.exec(delete(ReadingAttempt).where(ReadingAttempt.user_id == user_id))
    db.exec(delete(VocabEntry).where(VocabEntry.user_id == user_id))
    db.exec(delete(CustomPassage).where(CustomPassage.user_id == user_id))
    if delete_account:
        db.exec(delete(AuthSession).where(AuthSession.user_id == user_id))
        user = db.get(User, user_id)
        if user:
            db.delete(user)


# ---------------------------------------------------------------- public routes


@app.get("/api/health")
def health() -> dict:
    from .analysis.pronunciation import scorer

    return {
        "status": "ok",
        "version": app.version,
        "speech_model": {"name": settings.whisper_model, "loaded": transcriber.loaded, "error": transcriber.load_error},
        "feedback": {"enabled": settings.feedback_enabled, "model": settings.gemini_model if settings.feedback_enabled else None},
        "pronunciation_model": scorer.version,
        "embeddings": settings.embeddings_enabled,
        "registration": settings.allow_registration,
        "demo": settings.demo_enabled,
    }


@app.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    token = settings.metrics_token
    if settings.environment == "production" and (not token or not secrets.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}")):
        raise HTTPException(404, "Not found.")
    return observability.metrics_response()


@app.get("/api/questions")
def list_questions(part: int | None = Query(None, ge=1, le=3), follow_up_of: str | None = Query(None, max_length=40)) -> list[dict]:
    items = list(QUESTIONS.values())
    if part:
        items = [q for q in items if q.part == part]
    if follow_up_of:
        items = [q for q in items if q.follow_up_of == follow_up_of]
    return [as_dict(q) for q in items]


# ---------------------------------------------------------------- auth


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)


class DeleteAccountIn(BaseModel):
    password: str = Field(default="", max_length=128)


@app.post("/api/auth/register", status_code=201, dependencies=[rate_limit("register")])
def register(body: RegisterIn, request: Request, response: Response, db: DB) -> dict:
    if not settings.allow_registration:
        raise HTTPException(403, "Registration is closed.")
    email = body.email.lower()
    problem = password_problem(body.password, email)
    if problem:
        raise HTTPException(422, problem)
    if db.exec(select(User).where(User.email == email)).first():
        raise HTTPException(409, "An account with this e-mail already exists. Sign in instead.")
    first_user = db.exec(select(func.count()).select_from(User).where(col(User.is_demo).is_(False))).one() == 0
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password), role="admin" if first_user else "learner")
    db.add(user)
    db.flush()
    csrf = start_session(db, response, user, request)
    audit(db, "register", request, user.id)
    db.commit()
    observability.AUTH_EVENTS.labels("register").inc()
    return {"user": _user_dict(user), "csrf_token": csrf}


@app.post("/api/auth/login", dependencies=[rate_limit("login")])
def login(body: LoginIn, request: Request, response: Response, db: DB) -> dict:
    email = body.email.lower()
    user = db.exec(select(User).where(User.email == email)).first()
    generic = HTTPException(401, "E-mail or password is incorrect.")
    if user is None or user.is_demo:
        burn_time_for_unknown_user(body.password)
        audit(db, "login_failed", request, None, "unknown account")
        db.commit()
        observability.AUTH_EVENTS.labels("login_failed").inc()
        raise generic
    if is_locked(user):
        audit(db, "login_locked", request, user.id)
        db.commit()
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    if not verify_password(user.password_hash, body.password):
        register_failure(user)
        db.add(user)
        audit(db, "login_failed", request, user.id)
        db.commit()
        observability.AUTH_EVENTS.labels("login_failed").inc()
        raise generic
    register_success(user)
    from .security import _hasher

    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    db.add(user)
    csrf = start_session(db, response, user, request)
    audit(db, "login", request, user.id)
    db.commit()
    observability.AUTH_EVENTS.labels("login").inc()
    return {"user": _user_dict(user), "csrf_token": csrf}


@app.post("/api/auth/demo", status_code=201, dependencies=[rate_limit("demo")])
def demo_login(request: Request, response: Response, db: DB) -> dict:
    if not settings.demo_enabled:
        raise HTTPException(403, "The demo is switched off.")
    from .demo import seed_demo_user

    user = User(
        email=f"demo-{uuid4().hex[:12]}@demo.augus.invalid", name="Demo learner",
        password_hash=hash_password(secrets.token_urlsafe(24)), is_demo=True,
    )
    db.add(user)
    db.flush()
    seed_demo_user(db, user)
    csrf = start_session(db, response, user, request)
    audit(db, "demo_start", request, user.id)
    db.commit()
    observability.AUTH_EVENTS.labels("demo").inc()
    return {"user": _user_dict(user), "csrf_token": csrf}


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: DB, user: CurrentUser) -> None:
    end_session(db, response, request)
    audit(db, "logout", request, user.id)
    db.commit()


@app.get("/api/auth/me")
def me(request: Request, db: DB, user: Annotated[User | None, Depends(optional_user)]) -> dict:
    if user is None:
        return {"user": None, "csrf_token": None}
    return {"user": _user_dict(user), "csrf_token": request.cookies.get("augus_csrf")}


@app.post("/api/auth/password", status_code=204)
def change_password(body: PasswordIn, request: Request, response: Response, db: DB, user: CurrentUser) -> None:
    if user.is_demo:
        raise HTTPException(403, "Demo accounts can't change passwords.")
    if not verify_password(user.password_hash, body.current_password):
        audit(db, "password_change_failed", request, user.id)
        db.commit()
        raise HTTPException(400, "Your current password is incorrect.")
    problem = password_problem(body.new_password, user.email)
    if problem:
        raise HTTPException(422, problem)
    user.password_hash = hash_password(body.new_password)
    db.add(user)
    end_all_sessions(db, user.id)  # sign out every other device
    start_session(db, response, user, request)
    audit(db, "password_changed", request, user.id)
    db.commit()


class ProfileIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    target_band: float | None = Field(default=None, ge=4.0, le=9.0, multiple_of=0.5)
    allow_training_use: bool | None = None


@app.patch("/api/me")
def update_profile(body: ProfileIn, db: DB, user: CurrentUser) -> dict:
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(user, field, value.strip() if isinstance(value, str) else value)
    db.add(user)
    db.commit()
    return _user_dict(user)


@app.get("/api/me/export")
def export_data(request: Request, db: DB, user: CurrentUser) -> JSONResponse:
    attempts = db.exec(select(Attempt).where(Attempt.user_id == user.id).order_by(Attempt.created_at)).all()
    cards = db.exec(select(ReviewCard).where(ReviewCard.user_id == user.id)).all()
    states = db.exec(select(SkillState).where(SkillState.user_id == user.id)).all()
    audit(db, "data_export", request, user.id)
    db.commit()
    payload = {
        "exported_at": datetime.now(UTC).isoformat(),
        "account": _user_dict(user),
        "answers": [_full(a) for a in attempts],
        "review_cards": [c.model_dump(mode="json") for c in cards],
        "skills": [s.model_dump(mode="json") for s in states],
        "readings": [r.model_dump(mode="json") for r in db.exec(select(ReadingAttempt).where(ReadingAttempt.user_id == user.id)).all()],
        "words": [w.model_dump(mode="json") for w in db.exec(select(VocabEntry).where(VocabEntry.user_id == user.id)).all()],
    }
    return JSONResponse(payload, headers={"Content-Disposition": 'attachment; filename="augus-export.json"'})


@app.delete("/api/me", status_code=204)
def delete_account(body: DeleteAccountIn, request: Request, response: Response, db: DB, user: CurrentUser) -> None:
    if not user.is_demo and not verify_password(user.password_hash, body.password):
        raise HTTPException(400, "Your password is incorrect.")
    audit(db, "account_deleted", request, None, f"user {user.id}")
    _delete_user_data(db, user.id, delete_account=True)
    db.commit()
    response.delete_cookie("augus_session", path="/")
    response.delete_cookie("augus_csrf", path="/")


# ---------------------------------------------------------------- practice sessions and mock tests


class SessionIn(BaseModel):
    kind: str = Field(pattern="^(mock|daily)$")


@app.post("/api/sessions", status_code=201)
def create_session(body: SessionIn, db: DB, user: CurrentUser) -> dict:
    session = PracticeSession(kind=body.kind, user_id=user.id)
    db.add(session)
    db.commit()
    return {"id": session.id, "kind": session.kind, "created_at": session.created_at.isoformat()}


@app.get("/api/sessions/{session_id}")
def get_practice_session(session_id: str, db: DB, user: CurrentUser) -> dict:
    session = _get_session(db, user, session_id)
    attempts = db.exec(select(Attempt).where(Attempt.session_id == session_id, Attempt.user_id == user.id).order_by(Attempt.created_at)).all()
    overall = {}
    for criterion in ("fluency", "lexical", "grammar", "pronunciation"):
        mids = [a.bands[criterion]["mid"] for a in attempts if a.bands.get(criterion)]
        overall[criterion] = round(sum(mids) * 2 / len(mids)) / 2 if mids else None
    present = [v for v in overall.values() if v is not None]
    total = round(sum(present) * 2 / len(present)) / 2 if len(present) == 4 else None
    return {
        "id": session.id,
        "kind": session.kind,
        "created_at": session.created_at.isoformat(),
        "attempts": [_summary(a) for a in attempts],
        "bands": overall,
        "overall": total,
        "cefr": cefr_from_band(total),
    }


def _recent_topics(db: Session, user: User, n: int = 8) -> list[str]:
    attempts = db.exec(select(Attempt).where(Attempt.user_id == user.id).order_by(Attempt.created_at.desc()).limit(n)).all()
    return list({QUESTIONS[a.question_id].topic for a in attempts if a.question_id in QUESTIONS})


@app.post("/api/mock", status_code=201, dependencies=[rate_limit("agent")])
def start_mock(db: DB, user: CurrentUser) -> dict:
    state = examiner.start_test(seed=secrets.randbelow(2**31), avoid_topics=_recent_topics(db, user))
    session = PracticeSession(kind="mock", user_id=user.id, state=dict(state))
    db.add(session)
    db.commit()
    return {"session_id": session.id, **examiner.view(state)}


@app.get("/api/mock/{session_id}")
def mock_state(session_id: str, db: DB, user: CurrentUser) -> dict:
    session = _get_session(db, user, session_id)
    if session.kind != "mock" or not session.state:
        raise HTTPException(404, "Mock test not found.")
    return {"session_id": session.id, **examiner.view(session.state)}


@app.post("/api/mock/{session_id}/answer", dependencies=[rate_limit("analysis")])
async def mock_answer(session_id: str, db: DB, user: CurrentUser, audio: UploadFile = File(...)) -> dict:
    session = _get_session(db, user, session_id)
    state = session.state or {}
    view = examiner.view(state)
    if session.kind != "mock" or view["finished"] or not view["step"]:
        raise HTTPException(400, "This mock test is already finished.")
    question = examiner.resolve_question(state, view["step"]["question_id"])
    attempt, _ = await _analyse_and_store(db, user, question, audio, session.id)
    new_state = examiner.submit_answer(
        state, attempt.id, attempt.transcript, attempt.metrics.get("word_count", 0), attempt.metrics.get("relevance"),
    )
    session.state = dict(new_state)
    db.add(session)
    db.commit()
    return {"session_id": session.id, "attempt": _summary(attempt), **examiner.view(new_state)}


@app.post("/api/mock/{session_id}/skip")
def mock_skip(session_id: str, db: DB, user: CurrentUser) -> dict:
    session = _get_session(db, user, session_id)
    state = session.state or {}
    if session.kind != "mock" or examiner.view(state)["finished"]:
        raise HTTPException(400, "This mock test is already finished.")
    new_state = examiner.submit_answer(state, None, "", 0, None)
    session.state = dict(new_state)
    db.add(session)
    db.commit()
    return {"session_id": session.id, **examiner.view(new_state)}


# ---------------------------------------------------------------- answers


@app.post("/api/attempts", status_code=201, dependencies=[rate_limit("analysis")])
async def create_attempt(
    db: DB,
    user: CurrentUser,
    audio: UploadFile = File(...),
    question_id: str = Form(..., max_length=40),
    session_id: str | None = Form(None, max_length=40),
) -> dict:
    question = QUESTIONS.get(question_id)
    if not question:
        raise HTTPException(400, "Unknown question.")
    if session_id:
        _get_session(db, user, session_id)
    attempt, learner = await _analyse_and_store(db, user, question, audio, session_id)
    return {**_full(attempt, question), "learner": learner}


@app.get("/api/attempts")
def list_attempts(db: DB, user: CurrentUser, limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    attempts = db.exec(select(Attempt).where(Attempt.user_id == user.id).order_by(Attempt.created_at.desc()).limit(limit)).all()
    return [_summary(a) for a in attempts]


@app.get("/api/attempts/{attempt_id}")
def get_attempt(attempt_id: str, db: DB, user: CurrentUser) -> dict:
    attempt = _get_attempt(db, user, attempt_id)
    question = QUESTIONS.get(attempt.question_id)
    if question is None and attempt.session_id:
        session = db.get(PracticeSession, attempt.session_id)
        question = examiner.resolve_question(session.state if session else None, attempt.question_id)
    return _full(attempt, question)


@app.get("/api/attempts/{attempt_id}/audio")
def get_audio(attempt_id: str, db: DB, user: CurrentUser):
    attempt = _get_attempt(db, user, attempt_id)
    if not attempt.audio_file:
        raise HTTPException(404, "Recording not found.")
    path = (settings.audio_dir / attempt.audio_file).resolve()
    if path.parent != settings.audio_dir.resolve() or not path.exists():
        raise HTTPException(404, "Recording not found.")
    media = {".webm": "audio/webm", ".ogg": "audio/ogg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".mp3": "audio/mpeg"}
    return FileResponse(path, media_type=media.get(path.suffix, "application/octet-stream"), headers={"Cache-Control": "private, no-store"})


@app.delete("/api/attempts/{attempt_id}", status_code=204)
def delete_attempt(attempt_id: str, request: Request, db: DB, user: CurrentUser) -> None:
    attempt = _get_attempt(db, user, attempt_id)
    if attempt.audio_file:
        (settings.audio_dir / attempt.audio_file).unlink(missing_ok=True)
    db.exec(delete(Retry).where(Retry.attempt_id == attempt_id))
    db.delete(attempt)
    audit(db, "attempt_deleted", request, user.id)
    db.commit()


@app.post("/api/attempts/{attempt_id}/retry", dependencies=[rate_limit("analysis")])
async def retry_sentence(
    attempt_id: str,
    db: DB,
    user: CurrentUser,
    audio: UploadFile = File(...),
    target: str = Form(..., min_length=2, max_length=500),
    must_include: str | None = Form(None, max_length=200),
) -> dict:
    _get_attempt(db, user, attempt_id)
    path = await save_upload(audio)
    try:
        heard = (await run_in_threadpool(transcriber.transcribe, path)).text
    except Exception:
        log.exception("Retry transcription failed")
        raise HTTPException(503, "Could not analyse the recording. Try again.") from None
    finally:
        path.unlink(missing_ok=True)
    result = compare(target, heard, must_include)
    db.add(Retry(attempt_id=attempt_id, target=target, heard=heard, result=result))
    db.commit()
    return {"heard": heard, **result}


# ---------------------------------------------------------------- progress, coach, review


@app.get("/api/progress")
def progress(db: DB, user: CurrentUser) -> dict:
    attempts = db.exec(select(Attempt).where(Attempt.user_id == user.id).order_by(Attempt.created_at)).all()
    series = [
        {
            "id": a.id,
            "created_at": a.created_at.isoformat(),
            "part": a.part,
            **{c: (a.bands[c]["mid"] if a.bands.get(c) else None) for c in ("fluency", "lexical", "grammar", "pronunciation", "overall")},
            "speech_rate_wpm": a.metrics.get("speech_rate_wpm"),
            "fillers_per_min": a.metrics.get("fillers_per_min"),
            "long_pause_count": a.metrics.get("long_pause_count"),
            "lexical_diversity_mtld": a.metrics.get("lexical_diversity_mtld"),
            "pitch_variation_st": a.metrics.get("pitch_variation_st"),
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
    ids = [a.id for a in attempts]
    retries = db.exec(select(Retry).where(Retry.attempt_id.in_(ids))).all() if ids else []
    recent_overall = [s["overall"] for s in series[-5:] if s["overall"] is not None]
    level = round(sum(recent_overall) * 2 / len(recent_overall)) / 2 if recent_overall else None
    topics = Counter(QUESTIONS[a.question_id].topic for a in attempts if a.question_id in QUESTIONS)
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
        "level": {"band": level, "cefr": cefr_from_band(level), "target_band": user.target_band},
        "skills": coach.mastery_table(_skill_states(db, user.id)),
        "topics": [{"topic": t, "answers": topics.get(t, 0)} for t in sorted({q.topic for q in QUESTIONS.values()})],
    }


@app.get("/api/coach/plan")
def coach_plan(db: DB, user: CurrentUser) -> dict:
    now = datetime.now(UTC)
    due = db.exec(select(func.count()).select_from(ReviewCard).where(ReviewCard.user_id == user.id, ReviewCard.due <= now)).one()
    last = db.exec(select(Attempt).where(Attempt.user_id == user.id).order_by(Attempt.created_at.desc()).limit(10)).all()
    unclear = [w for a in last for w in (a.metrics.get("unclear_words") or [])]
    plan = coach.daily_plan(_skill_states(db, user.id), _recent_topics(db, user), due, list(dict.fromkeys(unclear)))
    plan["skills"] = coach.mastery_table(_skill_states(db, user.id))
    return plan


@app.get("/api/path")
def path(db: DB, user: CurrentUser) -> dict:
    from .learner.path import Facts, learning_path
    from .reading.passages import PASSAGES

    attempts = db.exec(select(Attempt).where(Attempt.user_id == user.id).order_by(Attempt.created_at.desc())).all()
    by_part = Counter(a.part for a in attempts if a.metrics.get("word_count", 0) >= 25)

    def mids(key: str) -> list[float]:
        return [a.bands[key]["mid"] for a in attempts if isinstance(a.bands.get(key), dict)]

    readings = db.exec(select(ReadingAttempt).where(ReadingAttempt.user_id == user.id)).all()
    best: dict[str, int] = {}
    for r in readings:
        best[r.passage_id] = max(best.get(r.passage_id, 0), int(r.result.get("overall", 0)))
    mock_scores = []
    for s in db.exec(select(PracticeSession).where(PracticeSession.user_id == user.id, PracticeSession.kind == "mock")).all():
        if s.state and examiner.view(s.state)["finished"]:
            overall = [a.bands["overall"]["mid"] for a in attempts if a.session_id == s.id and isinstance(a.bands.get("overall"), dict)]
            if overall:
                mock_scores.append(sum(overall) / len(overall))
    reviews = db.exec(select(func.coalesce(func.sum(ReviewCard.reviews), 0)).where(ReviewCard.user_id == user.id)).one()
    learnt = db.exec(select(func.count()).select_from(VocabEntry).where(VocabEntry.user_id == user.id, VocabEntry.status == "learnt")).one()
    facts = Facts(
        answers_by_part=dict(by_part), recent_overall=mids("overall"), recent_fluency=mids("fluency"),
        reading_best=best, passage_levels={p.id: p.level for p in PASSAGES.values()}, words_learnt=learnt,
        mock_overall=mock_scores, reviews_done=int(reviews), mastery=_skill_states(db, user.id),
    )
    return learning_path(facts)


@app.get("/api/review/due")
def review_due(db: DB, user: CurrentUser, limit: int = Query(20, ge=1, le=100)) -> dict:
    now = datetime.now(UTC)
    cards = db.exec(select(ReviewCard).where(ReviewCard.user_id == user.id, ReviewCard.due <= now).order_by(ReviewCard.due).limit(limit)).all()
    total = db.exec(select(func.count()).select_from(ReviewCard).where(ReviewCard.user_id == user.id)).one()
    return {
        "cards": [
            {"id": c.id, "kind": c.kind, "front": c.front, "back": c.back, "note": c.note, "skill": c.skill, "reviews": c.reviews}
            for c in cards
        ],
        "total_cards": total,
    }


class GradeIn(BaseModel):
    rating: int = Field(ge=1, le=4)


@app.post("/api/review/{card_id}")
def review_grade(card_id: str, body: GradeIn, db: DB, user: CurrentUser) -> dict:
    card = db.get(ReviewCard, card_id)
    if not card or card.user_id != user.id:
        raise HTTPException(404, "Card not found.")
    review.grade(card, body.rating)
    db.add(card)
    db.commit()
    return {"id": card.id, "due": card.due.isoformat(), "reviews": card.reviews}


@app.delete("/api/data", status_code=204)
def delete_all_data(request: Request, db: DB, user: CurrentUser) -> None:
    _delete_user_data(db, user.id)
    audit(db, "data_deleted", request, user.id)
    db.commit()


# ---------------------------------------------------------------- admin


@app.get("/api/admin/stats")
def admin_stats(db: DB, admin: Annotated[User, Depends(require_admin)]) -> dict:
    users = db.exec(select(func.count()).select_from(User).where(col(User.is_demo).is_(False))).one()
    attempts = db.exec(select(Attempt.metrics).order_by(Attempt.created_at.desc()).limit(200)).all()
    totals = sorted(m.get("timings", {}).get("total_s") for m in attempts if m.get("timings", {}).get("total_s"))

    def pct(p: float):
        return totals[min(int(p * len(totals)), len(totals) - 1)] if totals else None

    events = db.exec(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(30)).all()
    return {
        "users": users,
        "answers_sampled": len(totals),
        "latency_total_s": {"p50": pct(0.5), "p95": pct(0.95)},
        "recent_security_events": [{"at": e.created_at.isoformat(), "event": e.event, "ip": e.ip} for e in events],
    }


# ---------------------------------------------------------------- single-page app (production)

_dist = settings.frontend_dist
if _dist.exists() and (_dist / "index.html").exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        candidate = (_dist / full_path).resolve()
        if full_path and candidate.is_file() and _dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})


_ = client_ip  # re-exported for tests
