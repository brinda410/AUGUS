"""The learning path: six stages from first words to exam-ready, scored 0 to 100.

Each stage has goals that are measured from the learner's own data (answers, readings,
words, mock tests, review and skill mastery), never ticked by hand. Every goal gives
partial credit, so the proficiency score moves with every bit of practice. Stage ranges
follow the CEFR levels and the IELTS Speaking bands usually associated with them.
"""

from dataclasses import dataclass, field


@dataclass
class Facts:
    """Everything the path needs, gathered by the API from the database."""

    answers_by_part: dict[int, int] = field(default_factory=dict)
    recent_overall: list[float] = field(default_factory=list)  # newest first
    recent_fluency: list[float] = field(default_factory=list)
    reading_best: dict[str, int] = field(default_factory=dict)  # passage id -> best score
    passage_levels: dict[str, str] = field(default_factory=dict)  # passage id -> level
    words_learnt: int = 0
    mock_overall: list[float] = field(default_factory=list)  # finished mock tests
    reviews_done: int = 0
    mastery: dict[str, float] = field(default_factory=dict)


def _avg(xs: list[float], n: int) -> float:
    xs = xs[:n]
    return sum(xs) / len(xs) if xs else 0.0


def _readings(f: Facts, level: str, threshold: int) -> int:
    return sum(1 for pid, best in f.reading_best.items() if f.passage_levels.get(pid) == level and best >= threshold)


def _goal(key: str, label: str, current: float, target: float, link: str, fmt: str = "{:.0f}") -> dict:
    return {
        "key": key, "label": label, "current": round(current, 2), "target": target,
        "progress": round(min(current / target, 1.0), 3) if target else 1.0,
        "done": current >= target, "link": link, "display": f"{fmt.format(min(current, target))} / {fmt.format(target)}",
    }


def stages(f: Facts) -> list[dict]:
    mastered = sum(1 for p in f.mastery.values() if p >= 0.85)
    p1, p2, p3 = (f.answers_by_part.get(k, 0) for k in (1, 2, 3))
    band = "{:.1f}"
    return [
        {"key": "foundations", "title": "Foundations", "cefr": "A1–A2", "ielts": "Band 3–4", "span": (0, 15),
         "summary": "Read short texts aloud, learn your first words and answer simple questions about yourself.",
         "goals": [
             _goal("read_beginner", "Read 2 beginner passages with a score of 70+", _readings(f, "beginner", 70), 2, "/reading"),
             _goal("words_10", "Learn 10 words", f.words_learnt, 10, "/words"),
             _goal("part1_3", "Answer 3 Part 1 questions", p1, 3, "/practice/1"),
         ]},
        {"key": "everyday", "title": "Everyday English", "cefr": "A2–B1", "ielts": "Band 4–5", "span": (15, 30),
         "summary": "Speak about daily life in full sentences with fewer pauses.",
         "goals": [
             _goal("read_beginner_all", "Read all 3 beginner passages with 80+", _readings(f, "beginner", 80), 3, "/reading"),
             _goal("words_25", "Learn 25 words", f.words_learnt, 25, "/words"),
             _goal("part1_10", "Answer 10 Part 1 questions", p1, 10, "/practice/1"),
             _goal("fluency_5", "Reach fluency band 5.0 (average of last 5)", _avg(f.recent_fluency, 5), 5.0, "/practice/1", band),
         ]},
        {"key": "fluency", "title": "Building fluency", "cefr": "B1", "ielts": "Band 5–5.5", "span": (30, 50),
         "summary": "Talk for two minutes on a cue card and keep going when you are unsure.",
         "goals": [
             _goal("read_intermediate", "Read 2 intermediate passages with 75+", _readings(f, "intermediate", 75), 2, "/reading"),
             _goal("part2_3", "Give 3 Part 2 long turns", p2, 3, "/practice/2"),
             _goal("words_40", "Learn 40 words", f.words_learnt, 40, "/words"),
             _goal("overall_55", "Reach overall band 5.5 (average of last 5)", _avg(f.recent_overall, 5), 5.5, "/coach", band),
         ]},
        {"key": "range", "title": "Expanding range", "cefr": "B2", "ielts": "Band 6–6.5", "span": (50, 70),
         "summary": "Discuss abstract ideas, give reasons and examples, and use complex sentences.",
         "goals": [
             _goal("read_upper", "Read 2 upper-intermediate passages with 75+", _readings(f, "upper", 75), 2, "/reading"),
             _goal("part3_5", "Answer 5 Part 3 discussion questions", p3, 5, "/practice/3"),
             _goal("words_60", "Learn 60 words", f.words_learnt, 60, "/words"),
             _goal("reviews_30", "Complete 30 reviews", f.reviews_done, 30, "/review"),
             _goal("overall_65", "Reach overall band 6.5 (average of last 5)", _avg(f.recent_overall, 5), 6.5, "/coach", band),
         ]},
        {"key": "control", "title": "Advanced control", "cefr": "C1", "ielts": "Band 7", "span": (70, 85),
         "summary": "Speak flexibly and precisely under exam conditions.",
         "goals": [
             _goal("read_advanced", "Read 2 advanced passages with 75+", _readings(f, "advanced", 75), 2, "/reading"),
             _goal("mock_1", "Finish a full mock test", len(f.mock_overall), 1, "/mock-test"),
             _goal("words_80", "Learn 80 words", f.words_learnt, 80, "/words"),
             _goal("mastered_8", "Master 8 speaking skills", mastered, 8, "/coach"),
             _goal("overall_7", "Reach overall band 7.0 (average of last 5)", _avg(f.recent_overall, 5), 7.0, "/coach", band),
         ]},
        {"key": "exam", "title": "Exam ready", "cefr": "C1–C2", "ielts": "Band 7.5+", "span": (85, 100),
         "summary": "Perform consistently: high scores in full mock tests and every advanced passage.",
         "goals": [
             _goal("mock_75", "Score 7.5+ in 2 mock tests", sum(1 for b in f.mock_overall if b >= 7.5), 2, "/mock-test"),
             _goal("read_advanced_all", "Read all advanced passages with 85+", _readings(f, "advanced", 85), 3, "/reading"),
             _goal("words_100", "Learn 100 words", f.words_learnt, 100, "/words"),
             _goal("mastered_14", "Master 14 speaking skills", mastered, 14, "/coach"),
         ]},
    ]


def learning_path(f: Facts) -> dict:
    result = []
    score = 0.0
    current = None
    for st in stages(f):
        lo, hi = st.pop("span")
        progress = sum(g["progress"] for g in st["goals"]) / len(st["goals"])
        score += (hi - lo) * progress
        done = all(g["done"] for g in st["goals"])
        st.update({"from": lo, "to": hi, "progress": round(progress, 3), "done": done})
        if not done and current is None:
            current = st["key"]
        result.append(st)
    current = current or result[-1]["key"]
    stage = next(s for s in result if s["key"] == current)
    next_goals = sorted((g for g in stage["goals"] if not g["done"]), key=lambda g: -g["progress"])[:3]
    return {"score": round(score), "current_stage": current, "stages": result, "next": next_goals}
