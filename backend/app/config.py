"""Application settings, read from environment variables (or backend/.env) and validated at startup."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = Field(default="development", pattern="^(development|production|test)$")

    # Storage
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'augus.db'}"
    audio_dir: Path = BACKEND_DIR / "data" / "audio"
    max_upload_mb: int = Field(default=15, ge=1, le=50)

    # Speech recognition (faster-whisper)
    whisper_model: str = "small.en"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"

    # Language feedback (Gemini API). Optional: without a key the app still runs
    # and reports fluency, vocabulary and clarity measurements only.
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.6-flash"

    # Browser origins allowed to call the API
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator("gemini_api_key")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        return value or None

    @property
    def feedback_enabled(self) -> bool:
        return self.gemini_api_key is not None


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    if settings.database_url.startswith("sqlite:///"):
        Path(settings.database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    return settings
