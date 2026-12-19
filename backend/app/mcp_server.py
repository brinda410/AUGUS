"""AUGUS as an MCP server: AI assistants (Claude Desktop, Cursor, VS Code) can call the speech engine.

Run it over stdio from the `backend` folder:

    python -m app.mcp_server

Tools use the same code as the web app (speech recognition, alignment, prosody, the trained
pronunciation model), run locally, and need no account. Audio is read from a local file path;
only audio files under 25 MB are accepted.
"""

import random
from pathlib import Path
from typing import Literal

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from . import llm, vocab
from .questions import QUESTIONS, Question
from .reading import generate as writer
from .reading.passages import LEVELS, PASSAGES, Passage, as_dict

AUDIO_SUFFIXES = {".wav", ".mp3", ".m4a", ".webm", ".ogg", ".flac", ".mp4"}
MAX_AUDIO_BYTES = 25 * 1024 * 1024
Level = Literal["beginner", "intermediate", "upper", "advanced"]

server = MCPServer(
    name="augus",
    title="AUGUS speaking coach",
    version="1.0.0",
    instructions=(
        "AUGUS scores spoken English. Typical session: give the learner a passage (list_passages or "
        "write_passage) or an IELTS question (practice_question), ask them to record themselves, then pass "
        "the recording's file path to score_reading or analyze_answer. Report the specific words and tips "
        "the tools return rather than only the scores. Band scores are estimates, not official IELTS results. "
        "uk_pronunciation gives British pronunciation; check_word_usage checks a learner's sentence."
    ),
)

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


def audio_file(path: str) -> Path:
    """A local audio file the tools may read: exists, has an audio extension, at most 25 MB."""
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise ToolError(f"No file at {p}")
    if p.suffix.lower() not in AUDIO_SUFFIXES:
        raise ToolError(f"Not an audio file ({p.suffix}); use one of {', '.join(sorted(AUDIO_SUFFIXES))}")
    if p.stat().st_size > MAX_AUDIO_BYTES:
        raise ToolError("Recording is larger than 25 MB")
    return p


def _score_reading(path: Path, passage: Passage) -> dict:
    from .analysis.prosody import prosody_metrics
    from .reading.scoring import score_reading as score
    from .speech.transcriber import transcriber

    result = transcriber.transcribe(path)
    r = score(passage, result.words, prosody_metrics(result.audio))
    return {
        "passage": passage.title,
        "overall": r["overall"],
        "verdict": r["verdict"],
        "scores": r["scores"],
        "words_correct_per_minute": r["wcpm"],
        "target_wpm": r["target_wpm"],
        "misread": r["misread"],
        "skipped": r["skipped"],
        "unclear": r["unclear"],
        "counts": r["counts"],
        "tips": [f"{s['area']}: {s['tip']}" for s in r["suggestions"]],
        "heard": result.text,
    }


@server.tool(annotations=READ_ONLY)
async def score_reading(audio_path: str, text: str = "", passage_id: str = "", level: Level = "intermediate") -> dict:
    """Score a recording of someone reading a text aloud, word by word.

    Give either `passage_id` (from list_passages or write_passage) or the `text` that was read.
    `level` sets the target pace when `text` is given. Returns an overall score (0-100), scores for
    accuracy, pace, phrasing, clarity and expression, misread words with what was heard instead,
    skipped and unclear words, and tips.
    """
    path = audio_file(audio_path)
    if passage_id:
        if passage_id not in PASSAGES:
            raise ToolError(f"Unknown passage_id {passage_id!r}; call list_passages")
        passage = PASSAGES[passage_id]
    elif text.strip():
        passage = Passage("custom", level, "Your text", "", writer.clean(text))
    else:
        raise ToolError("Give passage_id or text")
    return await anyio.to_thread.run_sync(_score_reading, path, passage)


def _analyze(path: Path, question: Question) -> dict:
    from .pipeline import analyse

    out = analyse(path, question)
    m = out["metrics"]
    keep = ("word_count", "speech_rate_wpm", "articulation_rate_wpm", "pause_count", "long_pause_count", "filler_count",
            "fillers_per_min", "repetition_count", "mean_length_of_run", "lexical_diversity_mtld", "less_common_words",
            "pitch_variation_st", "monotone", "pronunciation_score", "relevance", "cue_card_coverage",
            "linking_types_used", "structure_types_used", "complex_types_used", "missing_complex")
    return {
        "transcript": out["transcript"],
        "duration_s": round(out["duration_s"], 1),
        "estimated_bands": out["bands"],
        "metrics": {k: m[k] for k in keep if k in m},
        "unclear_words": [w["word"] for w in m.get("word_clarity", []) if w.get("level") == "unclear"][:15],
        "feedback": out["feedback"],
        "feedback_status": out["feedback_status"],
        "note": "Bands are AUGUS estimates from measured features, not official IELTS scores.",
    }


@server.tool(annotations=READ_ONLY.model_copy(update={"open_world_hint": True}))
async def analyze_answer(audio_path: str, question: str, part: Literal[1, 2, 3] = 1, cue_card_points: list[str] | None = None) -> dict:
    """Analyse a spoken answer to an IELTS Speaking question.

    Returns the verbatim transcript (fillers kept), estimated bands for fluency, vocabulary, grammar
    and pronunciation, measurements such as speaking rate, pauses, fillers and the pronunciation
    model's score, unclear words, and language feedback quoting the learner (when a Gemini key is set).
    """
    path = audio_file(audio_path)
    q = Question(id="mcp", part=part, topic="", text=question.strip(), bullets=tuple(cue_card_points or ()))
    return await anyio.to_thread.run_sync(_analyze, path, q)


@server.tool(annotations=READ_ONLY)
def list_passages(level: Level | None = None) -> list[dict]:
    """Graded read-aloud passages (beginner A2 to advanced C1), each with the skill it trains."""
    return [
        {k: d[k] for k in ("id", "level", "cefr", "title", "focus", "word_count", "target_wpm", "text")}
        for d in (as_dict(p) for p in PASSAGES.values())
        if level is None or d["level"] == level
    ]


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True))
async def write_passage(request: str, level: Level = "intermediate") -> dict:
    """Write something to read aloud on any topic or genre ("a poem about the sea", "a job interview dialogue").

    Written in British English at the given level when a Gemini key is configured; otherwise the closest
    piece from AUGUS's library. Pass the returned text to score_reading.
    """
    if not 2 <= len(request.strip()) <= 200:
        raise ToolError("Request must be 2-200 characters")
    out = await anyio.to_thread.run_sync(writer.generate, request.strip(), level, [])
    return {**out, "cefr": LEVELS[level]["cefr"], "target_wpm": LEVELS[level]["target_wpm"], "word_count": len(out["text"].split())}


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True))
async def uk_pronunciation(word: str) -> dict:
    """British pronunciation of an English word: Received Pronunciation IPA, a UK recording URL when one
    exists, meanings and examples. Uses the Free Dictionary API (Wiktionary)."""
    out = await anyio.to_thread.run_sync(vocab.lookup, word)
    if not out:
        raise ToolError(f"No dictionary entry for {word!r}")
    return out


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True))
async def check_word_usage(word: str, sentence: str) -> dict:
    """Check that a learner's own sentence uses a word (any inflected form) and is a real sentence, not a copy
    of the dictionary example. Returns ok, problems to fix, and any natural collocation used."""
    entry = vocab.bank().get(word.strip().lower())
    if entry is None:
        info = await anyio.to_thread.run_sync(vocab.lookup, word)
        if not info:
            raise ToolError(f"No dictionary entry for {word!r}")
        entry = {"word": info["word"], "examples": [m["example"] for m in info["meanings"] if m.get("example")], "collocations": []}
    return vocab.check_sentence(entry, sentence)


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def practice_question(part: Literal[1, 2, 3] = 1, topic: str = "") -> dict:
    """A random IELTS Speaking question from AUGUS's bank. Part 2 questions include cue-card points.
    `topic` filters by topic name (e.g. "Work or study", "Travel"); leave empty for any."""
    pool = [q for q in QUESTIONS.values() if q.part == part and (not topic or topic.lower() in q.topic.lower())]
    if not pool:
        topics = sorted({q.topic for q in QUESTIONS.values() if q.part == part})
        raise ToolError(f"No Part {part} questions on {topic!r}; topics: {', '.join(topics)}")
    q = random.choice(pool)
    return {"part": q.part, "topic": q.topic, "question": q.text, "cue_card_points": list(q.bullets),
            "speaking_time": {1: "20-40 seconds", 2: "1-2 minutes after 1 minute to prepare", 3: "40-60 seconds"}[q.part],
            "language_feedback": llm.enabled()}


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
