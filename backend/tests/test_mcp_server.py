"""The MCP server, exercised through a real MCP client connected in-process."""

import json

import pytest
from mcp.client.client import Client

from app import llm, mcp_server, vocab
from app.reading.passages import PASSAGES
from app.speech import transcriber as transcriber_module
from app.speech.transcriber import Transcription

from .test_api import _fake_transcribe
from .test_reading_words import words_for

pytestmark = pytest.mark.anyio
TOOLS = {"score_reading", "analyze_answer", "list_passages", "write_passage", "uk_pronunciation", "check_word_usage", "practice_question"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def recording(tmp_path):
    path = tmp_path / "take.wav"
    path.write_bytes(b"RIFF" + b"\x00" * 64)  # the transcriber is faked; only the path checks run
    return path


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(llm, "generate", lambda prompt, schema: None)
    monkeypatch.setattr(vocab, "_dictionary", lambda term: [{"word": term, "phonetics": [{"text": "/ˈwɔːtə/"}],
                                                             "meanings": [{"partOfSpeech": "noun", "definitions": [{"definition": "A clear liquid."}]}]}])


def data(result):
    assert not result.is_error, result.content
    return result.structured_content if result.structured_content is not None else json.loads(result.content[0].text)


async def test_lists_all_tools_with_descriptions():
    async with Client(mcp_server.server) as client:
        tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == TOOLS
    assert all(t.description and len(t.description) > 40 for t in tools)
    score = next(t for t in tools if t.name == "score_reading")
    assert score.annotations.read_only_hint and "audio_path" in score.input_schema["properties"]


async def test_score_reading_by_passage_id(monkeypatch, recording):
    passage = PASSAGES["b-morning"]

    def fake(self, path):
        ws = words_for(passage.text.replace("seven", "eleven"))
        return Transcription(text=" ".join(w.text for w in ws), words=ws, duration_s=ws[-1].end + 0.5)

    monkeypatch.setattr(transcriber_module.Transcriber, "transcribe", fake)
    async with Client(mcp_server.server) as client:
        out = data(await client.call_tool("score_reading", {"audio_path": str(recording), "passage_id": "b-morning"}))
    assert out["misread"] == [{"word": "seven", "heard": "eleven"}] and out["tips"] and 0 < out["overall"] <= 100


async def test_analyze_answer(monkeypatch, recording):
    monkeypatch.setattr(transcriber_module.Transcriber, "transcribe", _fake_transcribe)
    async with Client(mcp_server.server) as client:
        out = data(await client.call_tool("analyze_answer", {"audio_path": str(recording), "question": "Describe your hometown."}))
    assert out["transcript"].startswith("um well") and set(out["estimated_bands"]) >= {"overall"}
    assert out["metrics"]["filler_count"] >= 2 and "not official" in out["note"]


@pytest.mark.parametrize(("path_kind", "message"), [("missing", "No file"), ("text", "Not an audio file")])
async def test_rejects_bad_paths(tmp_path, path_kind, message):
    path = tmp_path / ("nothing.wav" if path_kind == "missing" else "notes.txt")
    if path_kind == "text":
        path.write_text("secret")
    async with Client(mcp_server.server) as client:
        result = await client.call_tool("score_reading", {"audio_path": str(path), "text": "Hello there."})
    assert result.is_error and message in result.content[0].text


async def test_text_tools():
    async with Client(mcp_server.server) as client:
        passages = data(await client.call_tool("list_passages", {"level": "advanced"}))
        written = data(await client.call_tool("write_passage", {"request": "a poem about rain", "level": "beginner"}))
        question = data(await client.call_tool("practice_question", {"part": 2}))
        word = data(await client.call_tool("uk_pronunciation", {"word": "water"}))
        usage = data(await client.call_tool("check_word_usage", {"word": "commute", "sentence": "I commute to my office by metro every weekday."}))
    assert {p["level"] for p in (passages if isinstance(passages, list) else passages["result"])} == {"advanced"}
    assert written["kind"] == "poem" and written["source"] == "library"
    assert question["part"] == 2 and question["cue_card_points"]
    assert word["ipa_uk"] == "/ˈwɔːtə/"
    assert usage["ok"]
