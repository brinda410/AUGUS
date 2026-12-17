"""Audio upload handling shared by every route that accepts a recording."""

from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile

from .config import get_settings

MEDIA_TYPES = {".webm": "audio/webm", ".ogg": "audio/ogg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".mp3": "audio/mpeg"}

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


async def save_upload(upload: UploadFile) -> Path:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = bytearray()
    while chunk := await upload.read(1024 * 1024):
        data.extend(chunk)
        if len(data) > limit:
            raise HTTPException(413, f"Recording is larger than {get_settings().max_upload_mb} MB.")
    if len(data) < 1000:
        raise HTTPException(400, "The recording is empty. Check that your microphone is working.")
    ext = _sniff_audio(bytes(data[:16]))
    if ext is None:
        raise HTTPException(415, "Unsupported audio format.")
    path = get_settings().audio_dir / f"{uuid4().hex}{ext}"
    path.write_bytes(data)
    return path
