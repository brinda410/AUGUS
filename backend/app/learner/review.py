"""Spaced-repetition review cards (FSRS-6 scheduler) built from the learner's own answers.

Cards are created from:
- grammar corrections (front: what you said, back: the corrected sentence and the rule)
- vocabulary suggestions (front: your word, back: the better word and why)
- unclear words (front: the word, back: listen and repeat it clearly)

FSRS (Free Spaced Repetition Scheduler) models memory stability and difficulty per card
and schedules the next review for 90% recall probability.
"""

from datetime import datetime, timezone

from fsrs import Card, Rating, Scheduler
from sqlmodel import Session, select

from ..db import ReviewCard

_scheduler = Scheduler(desired_retention=0.9, enable_fuzzing=False)
MAX_NEW_PER_ANSWER = 6
RATINGS = {1: Rating.Again, 2: Rating.Hard, 3: Rating.Good, 4: Rating.Easy}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def cards_from_answer(user_id: str, attempt_id: str, metrics: dict, feedback: dict | None) -> list[ReviewCard]:
    cards: list[ReviewCard] = []
    if feedback:
        for g in feedback.get("grammar", [])[:4]:
            cards.append(ReviewCard(
                user_id=user_id, kind="grammar", skill=g.get("error_type", "other"),
                front=g["quote"], back=g["corrected_sentence"], note=g.get("explanation", ""),
                source_attempt_id=attempt_id,
            ))
        for v in feedback.get("vocabulary", [])[:3]:
            cards.append(ReviewCard(
                user_id=user_id, kind="vocabulary", skill="less_common",
                front=v["quote"], back=v["better"], note=v.get("why", ""), source_attempt_id=attempt_id,
            ))
    for word in (metrics.get("unclear_words") or [])[:2]:
        if len(word) > 3:
            cards.append(ReviewCard(
                user_id=user_id, kind="pronunciation", skill="clarity",
                front=word, back=f"Say “{word}” slowly, then at normal speed, stressing it clearly.",
                note="This word was hard to recognise in your answer.", source_attempt_id=attempt_id,
            ))
    for card in cards:
        card.fsrs = Card().to_dict()
        card.due = _now()
    return cards[:MAX_NEW_PER_ANSWER]


def add_cards(db: Session, cards: list[ReviewCard]) -> int:
    added = 0
    for card in cards:
        exists = db.exec(select(ReviewCard).where(ReviewCard.user_id == card.user_id, ReviewCard.front == card.front, ReviewCard.back == card.back)).first()
        if not exists:
            db.add(card)
            added += 1
    return added


def grade(card: ReviewCard, rating: int, when: datetime | None = None) -> ReviewCard:
    state = Card.from_dict(card.fsrs) if card.fsrs else Card()
    updated, _log = _scheduler.review_card(state, RATINGS[rating], review_datetime=when or _now())
    card.fsrs = updated.to_dict()
    card.due = updated.due
    card.reviews += 1
    if rating == 1:
        card.lapses += 1
    return card


def retrievability(card: ReviewCard, when: datetime | None = None) -> float | None:
    if not card.fsrs or not card.reviews:
        return None
    return float(_scheduler.get_card_retrievability(Card.from_dict(card.fsrs), current_datetime=when or _now()))
