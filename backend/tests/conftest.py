import os
import sys
import tempfile
from pathlib import Path

import pytest

# Isolated settings for every test run: temporary database and audio folder, no API keys,
# no model downloads (embeddings off, no pronunciation model file).
_TMP = Path(os.environ.get("PYTEST_TMP_AUGUS", Path(tempfile.gettempdir()) / "augus-tests"))
_TMP.mkdir(parents=True, exist_ok=True)
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["AUDIO_DIR"] = str(_TMP / "audio")
os.environ["MODEL_DIR"] = str(_TMP / "no-models")
os.environ["GEMINI_API_KEY"] = ""
os.environ["EMBEDDINGS_ENABLED"] = "false"
os.environ["FRONTEND_DIST"] = str(_TMP / "no-dist")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _clean_db():
    from sqlmodel import SQLModel

    from app.db import get_engine, init_db
    from app.security import limiter

    SQLModel.metadata.drop_all(get_engine())
    init_db()
    limiter.reset()
    yield
