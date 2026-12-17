"""Recording storage: see how much is kept and delete recordings in bulk.

Two ways to delete: `audio` removes the audio files but keeps transcripts, scores and progress;
`everything` removes the answers or readings completely.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, delete, select

from ..config import get_settings
from ..db import Attempt, ReadingAttempt, Retry, get_session
from ..security import CurrentUser, audit

router = APIRouter(prefix="/api/recordings", tags=["recordings"])
DB = Annotated[Session, Depends(get_session)]


def _size(name: str) -> int:
    if not name:
        return 0
    path = get_settings().audio_dir / name
    return path.stat().st_size if path.exists() else 0


@router.get("/usage")
def usage(db: DB, user: CurrentUser) -> dict:
    out = {}
    for kind, model in (("speaking", Attempt), ("reading", ReadingAttempt)):
        rows = db.exec(select(model).where(model.user_id == user.id)).all()
        with_audio = [r for r in rows if r.audio_file]
        out[kind] = {
            "count": len(rows),
            "with_audio": len(with_audio),
            "bytes": sum(_size(r.audio_file) for r in with_audio),
            "oldest": min((r.created_at for r in rows), default=None),
        }
    out["total_bytes"] = out["speaking"]["bytes"] + out["reading"]["bytes"]
    return out


class DeleteRequest(BaseModel):
    kind: Literal["speaking", "reading", "all"] = "all"
    mode: Literal["audio", "everything"] = "audio"
    older_than_days: int | None = Field(default=None, ge=0, le=3650)
    ids: list[str] | None = Field(default=None, max_length=500)


@router.post("/delete")
def delete_recordings(body: DeleteRequest, request: Request, db: DB, user: CurrentUser) -> dict:
    audio_dir = get_settings().audio_dir
    cutoff = datetime.now(UTC) - timedelta(days=body.older_than_days) if body.older_than_days is not None else None
    counts = {"speaking": 0, "reading": 0, "bytes_freed": 0}
    for kind, model in (("speaking", Attempt), ("reading", ReadingAttempt)):
        if body.kind not in (kind, "all"):
            continue
        q = select(model).where(model.user_id == user.id)
        if cutoff is not None:
            q = q.where(model.created_at < cutoff)
        if body.ids is not None:
            q = q.where(model.id.in_(body.ids))
        for row in db.exec(q).all():
            if row.audio_file:
                counts["bytes_freed"] += _size(row.audio_file)
                (audio_dir / row.audio_file).unlink(missing_ok=True)
            if body.mode == "everything":
                if kind == "speaking":
                    db.exec(delete(Retry).where(Retry.attempt_id == row.id))
                db.delete(row)
                counts[kind] += 1
            elif row.audio_file:
                row.audio_file = ""
                db.add(row)
                counts[kind] += 1
    audit(db, f"recordings_deleted_{body.mode}", request, user.id)
    db.commit()
    return counts
