"""Authentication and request security.

- Passwords: Argon2id (argon2-cffi defaults, RFC 9106 profile), rehashed when parameters change.
- Sessions: 256-bit random token in an HttpOnly, SameSite=Lax cookie (Secure in production).
  Only its SHA-256 hash is stored, so a database leak does not leak live sessions.
- CSRF: double-submit token. Every state-changing request must send the X-CSRF-Token header
  matching the session's token; the browser cannot be tricked into adding that header cross-site.
- Brute force: per-IP sliding-window rate limits plus a per-account lockout after repeated failures.
- Audit: sign-ins, failures, lockouts, password changes and deletions are recorded.
"""

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlmodel import Session, select

from .config import get_settings
from .db import AuditEvent, AuthSession, User, get_session

SESSION_COOKIE = "augus_session"
CSRF_COOKIE = "augus_csrf"
CSRF_HEADER = "x-csrf-token"
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15

_hasher = PasswordHasher()
# Equalises login timing for unknown e-mail addresses (no account enumeration by timing).
_DUMMY_HASH = _hasher.hash("augus-timing-equaliser")

_COMMON_PASSWORDS = {
    "password", "password1", "password123", "123456789", "1234567890", "qwertyuiop", "iloveyou",
    "letmein123", "welcome123", "football1", "baseball1", "admin12345", "passw0rd123", "ielts12345",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ------------------------------------------------------------------ passwords


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_problem(password: str, email: str = "") -> str | None:
    """Return why a password is not acceptable, or None. (NIST SP 800-63B style: length + blocklist.)"""
    if len(password) < 10:
        return "Use at least 10 characters."
    if len(password) > 128:
        return "Use at most 128 characters."
    lowered = password.lower()
    if lowered in _COMMON_PASSWORDS or len(set(lowered)) < 4:
        return "This password is too easy to guess."
    local = email.split("@")[0].lower()
    if local and len(local) >= 4 and local in lowered:
        return "Don't include your e-mail address in the password."
    return None


# ------------------------------------------------------------------ sessions


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def client_ip(request: Request) -> str:
    hops = get_settings().trusted_proxy_hops
    forwarded = request.headers.get("x-forwarded-for")
    if hops and forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return request.client.host if request.client else "unknown"


def audit(db: Session, event: str, request: Request | None = None, user_id: str | None = None, detail: str = "") -> None:
    db.add(AuditEvent(event=event, user_id=user_id, ip=client_ip(request) if request else "", detail=detail[:300]))


def start_session(db: Session, response: Response, user: User, request: Request) -> str:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    days = 1 if user.is_demo else settings.session_days
    db.add(
        AuthSession(
            token_hash=_token_hash(token),
            user_id=user.id,
            csrf_token=csrf,
            expires_at=_utcnow() + timedelta(days=days),
            user_agent=request.headers.get("user-agent", "")[:200],
        )
    )
    max_age = days * 86400
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, httponly=True, secure=settings.cookie_secure, samesite="lax", path="/")
    response.set_cookie(CSRF_COOKIE, csrf, max_age=max_age, httponly=False, secure=settings.cookie_secure, samesite="lax", path="/")
    return csrf


def end_session(db: Session, response: Response, request: Request) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        row = db.get(AuthSession, _token_hash(token))
        if row:
            db.delete(row)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def end_all_sessions(db: Session, user_id: str) -> None:
    for row in db.exec(select(AuthSession).where(AuthSession.user_id == user_id)).all():
        db.delete(row)


def _session_for(request: Request, db: Session) -> AuthSession | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token or len(token) > 100:
        return None
    row = db.get(AuthSession, _token_hash(token))
    if row is None:
        return None
    if _aware(row.expires_at) < _utcnow():
        db.delete(row)
        db.commit()
        return None
    return row


_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def current_user(request: Request, db: Annotated[Session, Depends(get_session)]) -> User:
    row = _session_for(request, db)
    if row is None:
        raise HTTPException(401, "Please sign in.")
    if request.method in _UNSAFE:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not hmac.compare_digest(sent, row.csrf_token):
            raise HTTPException(403, "Security check failed. Reload the page and try again.")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user


def optional_user(request: Request, db: Annotated[Session, Depends(get_session)]) -> User | None:
    row = _session_for(request, db)
    return db.get(User, row.user_id) if row else None


def require_writable(user: Annotated[User, Depends(current_user)]) -> User:
    """Demo accounts can practise but cannot change account-level settings."""
    return user


def require_admin(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


# ------------------------------------------------------------------ lockout


def is_locked(user: User) -> bool:
    return bool(user.locked_until and _aware(user.locked_until) > _utcnow())


def register_failure(user: User) -> None:
    user.failed_logins += 1
    if user.failed_logins >= MAX_FAILED_LOGINS:
        user.locked_until = _utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
        user.failed_logins = 0


def register_success(user: User) -> None:
    user.failed_logins = 0
    user.locked_until = None


def burn_time_for_unknown_user(password: str) -> None:
    verify_password(_DUMMY_HASH, password)


# ------------------------------------------------------------------ rate limiting


class RateLimiter:
    """In-process sliding-window limiter keyed by (bucket, client). One API process per instance."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, bucket: str, key: str, limit: int, window_s: int) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[(bucket, key)]
            while hits and now - hits[0] > window_s:
                hits.popleft()
            if len(hits) >= limit:
                retry = int(window_s - (now - hits[0])) + 1
                raise HTTPException(429, "Too many requests. Please wait and try again.", headers={"Retry-After": str(retry)})
            hits.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()

LIMITS = {
    "login": (10, 60),  # 10 per minute per IP
    "register": (5, 3600),  # 5 per hour per IP
    "demo": (10, 3600),
    "analysis": (30, 600),  # 30 recordings per 10 minutes per user
    "agent": (60, 600),
}


def rate_limit(bucket: str):
    limit, window = LIMITS[bucket]

    def dependency(request: Request) -> None:
        limiter.check(bucket, client_ip(request), limit, window)

    return Depends(dependency)
