"""Examiner agent: a LangGraph state machine that runs a full IELTS-style Speaking test.

Graph (one invocation per event; state is persisted with the practice session):

    START ─▶ route ─┬─(start)──▶ plan_test ──────────────────────┐
                    └─(answer)─▶ record_answer ─▶ maybe_probe ───┤
                                                                  ▼
                                                               advance ─▶ END

- plan_test: two Part 1 topics (avoiding the learner's recent topics), one Part 2 cue card,
  and Part 3 questions linked to the same cue card, as in the real test.
- record_answer: stores what was said (transcript excerpt, word count, relevance).
- maybe_probe: like a real examiner, asks a short follow-up when a Part 3 answer is
  underdeveloped. With a Gemini key the probe is generated from the candidate's own words;
  otherwise it is chosen from examiner probe templates. At most one probe per Part 3 question.
- advance: moves to the next step and returns the examiner's script, timing rules
  (Part 2: 60 s preparation, up to 120 s speaking) and progress.

Every run is traced to LangSmith when LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set.
`evals/examiner_eval.py` checks structural compliance over many simulated tests.
"""

import logging
import random
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from ..config import get_settings
from ..questions import QUESTIONS, Question, as_dict

log = logging.getLogger(__name__)

PART1_TOPICS = 2
PART1_PER_TOPIC = 2
PART3_QUESTIONS = 3
PROBE_BELOW_WORDS = 45
MAX_PROBES = 2

INTROS = {
    1: "In this first part, I'd like to ask you some questions about yourself.",
    2: "Now I'm going to give you a topic, and I'd like you to talk about it for one to two minutes. You have one minute to think about what you're going to say. You can make some notes if you wish.",
    3: "We've been talking about {topic}. I'd like to discuss with you one or two more general questions related to this.",
}
CLOSING = "Thank you. That is the end of the speaking test."

PROBES = [
    "Why do you think that is?",
    "Could you give me an example of that?",
    "How might that change in the future?",
    "Do you think everyone would agree with that?",
]


class Step(TypedDict, total=False):
    part: int
    question_id: str
    text: str
    topic: str
    bullets: list[str]
    probe: bool
    prep_s: int
    max_s: int


class ExamState(TypedDict, total=False):
    event: Literal["start", "answer"]
    seed: int
    avoid_topics: list[str]
    steps: list[Step]
    index: int
    answers: list[dict[str, Any]]
    generated: dict[str, dict[str, Any]]
    probes_used: int
    last_answer: dict[str, Any]
    finished: bool
    script: str


def _step(q: Question, probe: bool = False) -> Step:
    timing = {1: (0, 60), 2: (60, 120), 3: (0, 90)}[q.part]
    return {
        "part": q.part, "question_id": q.id, "text": q.text, "topic": q.topic,
        "bullets": list(q.bullets), "probe": probe, "prep_s": timing[0], "max_s": timing[1],
    }


# ------------------------------------------------------------------ nodes


def route(state: ExamState) -> str:
    return "plan_test" if state.get("event") == "start" else "record_answer"


def plan_test(state: ExamState) -> ExamState:
    rng = random.Random(state.get("seed"))
    avoid = set(state.get("avoid_topics") or [])
    part1_topics = sorted({q.topic for q in QUESTIONS.values() if q.part == 1})
    fresh = [t for t in part1_topics if t not in avoid] or part1_topics
    topics = rng.sample(fresh, k=min(PART1_TOPICS, len(fresh)))
    steps: list[Step] = []
    for topic in topics:
        pool = [q for q in QUESTIONS.values() if q.part == 1 and q.topic == topic]
        for q in rng.sample(pool, k=min(PART1_PER_TOPIC, len(pool))):
            steps.append(_step(q))
    cards = [q for q in QUESTIONS.values() if q.part == 2]
    fresh_cards = [c for c in cards if c.topic not in avoid] or cards
    card = rng.choice(fresh_cards)
    steps.append(_step(card))
    follow = [q for q in QUESTIONS.values() if q.follow_up_of == card.id]
    for q in follow[:PART3_QUESTIONS]:
        steps.append(_step(q))
    return {"steps": steps, "index": -1, "answers": [], "generated": {}, "probes_used": 0, "finished": False}


def record_answer(state: ExamState) -> ExamState:
    answer = state.get("last_answer") or {}
    answers = list(state.get("answers") or [])
    current = state["steps"][state["index"]]
    answers.append({
        "question_id": current["question_id"],
        "part": current["part"],
        "attempt_id": answer.get("attempt_id"),
        "word_count": int(answer.get("word_count", 0)),
        "relevance": answer.get("relevance"),
        "excerpt": (answer.get("transcript") or "")[:400],
    })
    return {"answers": answers}


def _generated_probe(question: str, transcript: str) -> str | None:
    settings = get_settings()
    if not settings.feedback_enabled or not transcript.strip():
        return None
    try:
        from google import genai

        client = genai.Client(api_key=settings.gemini_api_key)
        prompt = (
            "You are an IELTS Speaking examiner in Part 3. The candidate's answer was short. "
            "Ask ONE short follow-up question (max 15 words) that pushes them to develop or justify "
            "their own idea. Refer to what they said. Return only the question.\n\n"
            f"Question: {question}\nCandidate: {transcript[:800]}"
        )
        text = client.models.generate_content(model=settings.gemini_model, contents=prompt).text or ""
        text = text.strip().strip('"').split("\n")[0]
        return text if 3 <= len(text.split()) <= 20 and text.endswith("?") else None
    except Exception as exc:  # noqa: BLE001 - network, quota: fall back to a template probe
        log.warning("Probe generation failed: %s", type(exc).__name__)
        return None


def maybe_probe(state: ExamState) -> ExamState:
    current = state["steps"][state["index"]]
    last = state["answers"][-1]
    if current["part"] != 3 or current.get("probe") or state.get("probes_used", 0) >= MAX_PROBES:
        return {}
    if last["word_count"] >= PROBE_BELOW_WORDS:
        return {}
    rng = random.Random((state.get("seed") or 0) + state["index"])
    text = _generated_probe(current["text"], last["excerpt"]) or rng.choice(PROBES)
    probe_id = f"gen-{state['index']}-{state.get('seed', 0) % 100000}"
    generated = dict(state.get("generated") or {})
    generated[probe_id] = {"id": probe_id, "part": 3, "topic": current["topic"], "text": text, "bullets": [], "follow_up_of": current["question_id"]}
    steps = list(state["steps"])
    steps.insert(state["index"] + 1, {**current, "question_id": probe_id, "text": text, "probe": True, "bullets": []})
    return {"steps": steps, "generated": generated, "probes_used": state.get("probes_used", 0) + 1}


def advance(state: ExamState) -> ExamState:
    index = state.get("index", -1) + 1
    steps = state["steps"]
    if index >= len(steps):
        return {"index": len(steps), "finished": True, "script": CLOSING}
    step = steps[index]
    previous_part = steps[index - 1]["part"] if index > 0 else None
    script = ""
    if step["part"] != previous_part:
        intro = INTROS[step["part"]]
        if step["part"] == 3:
            intro = intro.format(topic=steps[index - 1]["topic"].lower() if index else "this topic")
        script = intro + " "
    script += step["text"]
    return {"index": index, "finished": False, "script": script}


def _build():
    graph = StateGraph(ExamState)
    graph.add_node("plan_test", plan_test)
    graph.add_node("record_answer", record_answer)
    graph.add_node("maybe_probe", maybe_probe)
    graph.add_node("advance", advance)
    graph.add_conditional_edges(START, route, {"plan_test": "plan_test", "record_answer": "record_answer"})
    graph.add_edge("plan_test", "advance")
    graph.add_edge("record_answer", "maybe_probe")
    graph.add_edge("maybe_probe", "advance")
    graph.add_edge("advance", END)
    return graph.compile()


examiner_graph = _build()


# ------------------------------------------------------------------ public API


def start_test(seed: int, avoid_topics: list[str] | None = None) -> ExamState:
    state: ExamState = {"event": "start", "seed": seed, "avoid_topics": avoid_topics or []}
    return examiner_graph.invoke(state)


def submit_answer(state: ExamState, attempt_id: str | None, transcript: str, word_count: int, relevance: str | None) -> ExamState:
    if state.get("finished"):
        return state
    update: ExamState = {
        **state,
        "event": "answer",
        "last_answer": {"attempt_id": attempt_id, "transcript": transcript, "word_count": word_count, "relevance": relevance},
    }
    return examiner_graph.invoke(update)


def view(state: ExamState) -> dict:
    """What the client needs to show: the current step, examiner script and progress."""
    steps = state.get("steps") or []
    index = state.get("index", 0)
    current = steps[index] if 0 <= index < len(steps) else None
    question = None
    if current:
        base = QUESTIONS.get(current["question_id"])
        question = as_dict(base) if base else dict(state.get("generated", {}).get(current["question_id"], {}))
        question.setdefault("follow_up_of", None)
    return {
        "finished": bool(state.get("finished")),
        "script": state.get("script", ""),
        "step": current,
        "question": question,
        "progress": {"index": min(index, len(steps)), "total": len(steps), "part": current["part"] if current else None},
        "answers": state.get("answers", []),
    }


def resolve_question(state: ExamState | None, question_id: str) -> Question | None:
    """Questions generated by the examiner (probes) exist only in the session state."""
    if question_id in QUESTIONS:
        return QUESTIONS[question_id]
    data = (state or {}).get("generated", {}).get(question_id)
    if not data:
        return None
    return Question(id=data["id"], part=data["part"], topic=data["topic"], text=data["text"], follow_up_of=data.get("follow_up_of"))
