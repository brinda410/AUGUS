"""The coach: today's plan and targeted drills, chosen from the learner model.

The plan follows the daily loop in docs/ARCHITECTURE_PLAN.md: warm-up (Part 1),
long turn (Part 2), drills for the two weakest sub-skills, then due review cards.
Drills are templates per skill, filled with the learner's own words where possible
(their unclear words, their grammar mistakes), so practice targets what they actually said.
"""

import random
from datetime import datetime, timezone

from ..questions import QUESTIONS, as_dict
from .skills import MASTERED, P_INIT, SKILLS

DRILLS: dict[str, dict] = {
    "fillers": {
        "title": "Silent pause instead of 'um'",
        "steps": [
            "Answer the warm-up question below for 45 seconds.",
            "Whenever you feel an 'um' coming, close your mouth and pause silently for one beat instead.",
            "Use a thinking phrase once: “That's an interesting question…” or “Let me think…”.",
        ],
        "kind": "speak",
    },
    "long_pauses": {
        "title": "Keep talking with fallback phrases",
        "steps": [
            "Learn three bridges: “What I mean is…”, “Another thing is…”, “For example…”.",
            "Answer the question below; if you get stuck, use a bridge instead of stopping.",
        ],
        "kind": "speak",
    },
    "speech_rate": {
        "title": "Shadow at natural speed",
        "steps": [
            "Press Listen and read along silently.",
            "Press Listen again and speak at the same time as the voice (shadowing).",
            "Record yourself once at that speed.",
        ],
        "kind": "shadow",
        "text": "Personally, I think the best way to relax after a long day is to go for a walk, because it clears my head and gives me time to think about something other than work.",
    },
    "runs": {
        "title": "Chunk your ideas",
        "steps": [
            "Say each chunk without stopping: “In my opinion / the main reason is that / people have less free time / than they used to.”",
            "Answer the question below in chunks of 5–8 words, pausing only between chunks.",
        ],
        "kind": "speak",
    },
    "linking": {
        "title": "Three kinds of linking",
        "steps": [
            "Answer the question below using one contrast word (however, although), one cause word (because, that's why) and one example phrase (for instance).",
        ],
        "kind": "speak",
    },
    "relevance": {
        "title": "Answer first, then extend",
        "steps": [
            "Start with a direct answer in the first sentence.",
            "Add a reason, then an example, then (optionally) a contrast: A–R–E–C.",
        ],
        "kind": "speak",
    },
    "cue_card": {
        "title": "One minute plan for a cue card",
        "steps": [
            "Write one or two keywords per bullet point in the notes box (60 seconds).",
            "Speak for 2 minutes, ticking off each bullet as you cover it.",
        ],
        "kind": "part2",
    },
    "lexical_diversity": {
        "title": "Paraphrase, don't repeat",
        "steps": [
            "Take the key word from the question below and say it three different ways (e.g. “important” → crucial, essential, makes a big difference).",
            "Answer without repeating the question's key words.",
        ],
        "kind": "speak",
    },
    "less_common": {
        "title": "Topic collocations",
        "steps": [
            "Use two of these in your answer: “a breath of fresh air”, “broaden my horizons”, “a far cry from”, “on a tight budget”, “highly recommend”.",
        ],
        "kind": "speak",
    },
    "complex_grammar": {
        "title": "Add one complex structure per answer",
        "steps": [
            "Use a conditional (“If I had more time, I would…”), a relative clause (“a friend who…”) and the present perfect (“I've always…”).",
        ],
        "kind": "speak",
    },
    "grammar_accuracy": {
        "title": "Fix and re-say your own mistakes",
        "steps": ["Open your review cards and say each corrected sentence aloud twice."],
        "kind": "review",
    },
    "verb_tense": {
        "title": "Past story in past tenses",
        "steps": [
            "Describe what you did last weekend in five sentences, all in the past simple.",
            "Add one past continuous: “While I was …, I …”.",
        ],
        "kind": "speak",
    },
    "article": {
        "title": "a / an / the check",
        "steps": [
            "Describe your room: first mention with a/an (“a desk”), then the (“the desk is near the window”).",
        ],
        "kind": "speak",
    },
    "subject_verb_agreement": {
        "title": "He / she / it + s",
        "steps": ["Describe a friend's daily routine in the present simple: “She gets up…, she works…, she doesn't…”."],
        "kind": "speak",
    },
    "preposition": {
        "title": "Time and place prepositions",
        "steps": ["Say five sentences with in / on / at: “at 7 o'clock”, “on Monday”, “in July”, “at home”, “in the city”."],
        "kind": "speak",
    },
    "clarity": {
        "title": "Clear word endings",
        "steps": [
            "Say each word below slowly, then at normal speed, pronouncing the last sound clearly.",
        ],
        "kind": "words",
    },
    "intonation": {
        "title": "Stress the important word",
        "steps": [
            "Read the sentence below three times, stressing a different bold word each time, and notice how the meaning changes.",
            "“I *really* enjoyed it.” / “I really *enjoyed* it.” / “*I* really enjoyed it.”",
        ],
        "kind": "shadow",
        "text": "I really enjoyed it, but honestly, I wouldn't do it again.",
    },
}


def mastery_table(states: dict[str, float]) -> list[dict]:
    rows = []
    for key, skill in SKILLS.items():
        p = states.get(key)
        rows.append({
            "skill": key,
            "label": skill.label,
            "criterion": skill.criterion,
            "description": skill.description,
            "mastery": round(p, 3) if p is not None else None,
            "mastered": p is not None and p >= MASTERED,
        })
    return rows


def weakest(states: dict[str, float], n: int = 2) -> list[str]:
    observed = [(p, k) for k, p in states.items() if k in DRILLS]
    if not observed:
        return ["linking", "complex_grammar"][:n]
    observed.sort()
    return [k for p, k in observed if p < MASTERED][:n] or [observed[0][1]]


def daily_plan(states: dict[str, float], recent_topics: list[str], due_cards: int, unclear_words: list[str], seed: int | None = None) -> dict:
    rng = random.Random(seed if seed is not None else datetime.now(timezone.utc).strftime("%Y%m%d"))
    part1 = [q for q in QUESTIONS.values() if q.part == 1 and q.topic not in recent_topics] or [q for q in QUESTIONS.values() if q.part == 1]
    part2 = [q for q in QUESTIONS.values() if q.part == 2 and q.topic not in recent_topics] or [q for q in QUESTIONS.values() if q.part == 2]
    warmup = rng.sample(part1, k=min(2, len(part1)))
    card = rng.choice(part2)

    drills = []
    for key in weakest(states):
        template = dict(DRILLS[key])
        template["skill"] = key
        template["label"] = SKILLS[key].label
        template["mastery"] = round(states.get(key, P_INIT), 3)
        if template["kind"] == "words":
            template["words"] = unclear_words[:6] or ["thirty", "three", "world", "comfortable", "vegetable", "clothes"]
        if template["kind"] in ("speak",):
            template["question"] = as_dict(rng.choice(part1))
        drills.append(template)

    return {
        "date": datetime.now(timezone.utc).date().isoformat(),
        "steps": [
            {"key": "warmup", "title": "Warm-up", "minutes": 3, "questions": [as_dict(q) for q in warmup]},
            {"key": "long_turn", "title": "Long turn", "minutes": 4, "question": as_dict(card)},
            {"key": "drills", "title": "Targeted drills", "minutes": 5, "drills": drills},
            {"key": "review", "title": "Review", "minutes": 3, "due_cards": due_cards},
        ],
        "focus": [d["label"] for d in drills],
    }
