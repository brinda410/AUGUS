"""Application settings, read from environment variables (or backend/.env) and validated at startup."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = Field(default="development", pattern="^(development|production|test)$")

    # Storage
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'augus.db'}"
    audio_dir: Path = BACKEND_DIR / "data" / "audio"
    model_dir: Path = BACKEND_DIR / "models"  # trained AUGUS models (pronunciation scorer)
    max_upload_mb: int = Field(default=15, ge=1, le=50)
    # Recordings older than this are deleted automatically (0 = keep until the user deletes them)
    audio_retention_days: int = Field(default=90, ge=0, le=3650)

    # Speech recognition (faster-whisper)
    whisper_model: str = "small.en"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"

    # Language feedback and agents (Gemini API). Optional: without a key the app still runs,
    # using its offline analysis and rule-based coach.
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.6-flash"

    # Sentence embeddings for answer relevance (ONNX, runs on CPU)
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embeddings_enabled: bool = True

    # Security
    session_days: int = Field(default=14, ge=1, le=90)
    cookie_secure: bool | None = None  # defaults to True in production
    allow_registration: bool = True
    demo_enabled: bool = True
    trusted_proxy_hops: int = Field(default=0, ge=0, le=3)  # 1 behind a reverse proxy or CDN (Render, Cloudflare)
    # When set, every request must carry X-Origin-Verify with this value (added by a CDN in front),
    # so the server cannot be reached around the CDN.
    origin_verify_secret: str | None = None
    metrics_token: str | None = None  # bearer token for /metrics in production

    # Built frontend served by the API in production (one container, one origin)
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"

    # Browser origins allowed to call the API (development only; production is same-origin)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator("database_url")
    @classmethod
    def _postgres_driver(cls, value: str) -> str:
        """Hosted Postgres URLs (Neon, Render) start with postgres:// or postgresql://; use the psycopg 3 driver."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @field_validator("gemini_api_key")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        return value or None

    @model_validator(mode="after")
    def _production_checks(self) -> "Settings":
        if self.cookie_secure is None:
            self.cookie_secure = self.environment == "production"
        if self.environment == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production (the app is served over HTTPS).")
        return self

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
