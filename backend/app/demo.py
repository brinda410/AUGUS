"""Demo accounts: a sandbox learner pre-filled with realistic practice history.

`demo_data.json` holds answers produced by running the real pipeline on sample recordings
(see `scripts/build_demo_data.py`). Each demo account gets its own copy, spread over the
last two weeks, so the Progress, Coach and Review pages have something to show. Demo
accounts are deleted automatically after 24 hours.
"""

import json
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from sqlmodel import Session

from .db import Attempt, SkillState, User
from .learner import review, skills

DATA_FILE = Path(__file__).with_name("demo_data.json")


@lru_cache
def _load() -> list[dict]:
    if not DATA_FILE.exists():
        return []
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def seed_demo_user(db: Session, user: User) -> int:
    answers = _load()
    now = datetime.now(timezone.utc)
    states: dict[str, SkillState] = {}
    for i, item in enumerate(answers):
        created = now - timedelta(days=(len(answers) - i) * 13 / max(len(answers), 1), hours=i % 5)
        attempt = Attempt(
            user_id=user.id, created_at=created, part=item["part"], question_id=item["question_id"],
            question_text=item["question_text"], audio_file="", duration_s=item["duration_s"],
            transcript=item["transcript"], words=item["words"], metrics=item["metrics"], bands=item["bands"],
            feedback=item.get("feedback"), feedback_status=item.get("feedback_status", "disabled"),
        )
        db.add(attempt)
        db.flush()
        for key, correct in skills.observations(attempt.metrics, attempt.feedback, attempt.part).items():
            state = states.get(key) or SkillState(user_id=user.id, skill=key, p_mastery=skills.P_INIT)
            state.p_mastery = skills.bkt_update(state.p_mastery, correct)
            state.observations += 1
            state.correct += int(correct)
            states[key] = state
        review.add_cards(db, review.cards_from_answer(user.id, attempt.id, attempt.metrics, attempt.feedback))
    for state in states.values():
        db.add(state)
    return len(answers)
