import os
import sys
from pathlib import Path

import pytest

# Isolated settings for every test run: temporary database and audio folder, no API key.
_TMP = Path(os.environ.get("PYTEST_TMP_AUGUS", "/tmp/augus-tests"))
_TMP.mkdir(parents=True, exist_ok=True)
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP / 'test.db'}"
os.environ["AUDIO_DIR"] = str(_TMP / "audio")
os.environ["GEMINI_API_KEY"] = ""

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _clean_db():
    from sqlmodel import SQLModel

    from app.db import get_engine, init_db

    SQLModel.metadata.drop_all(get_engine())
    init_db()
    yield
