# syntax=docker/dockerfile:1.7
# One image: the FastAPI backend serves the built React app (same origin, no CORS).

# ---------------------------------------------------------------- frontend build
FROM node:25-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------- runtime
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/data/cache/huggingface \
    FASTEMBED_CACHE_PATH=/data/cache/fastembed \
    AUDIO_DIR=/data/audio \
    DATABASE_URL=sqlite:////data/augus.db \
    FRONTEND_DIST=/app/frontend/dist \
    MODEL_DIR=/app/backend/models

# libgomp: OpenMP runtime for CTranslate2 (Whisper) and LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 augus

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/app ./app
COPY backend/models ./models
COPY --from=web /web/dist /app/frontend/dist

RUN mkdir -p /data && chown -R augus:augus /data
USER augus
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD curl -fsS -H "X-Origin-Verify: ${ORIGIN_VERIFY_SECRET:-}" http://127.0.0.1:8000/api/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--workers", "1"]
