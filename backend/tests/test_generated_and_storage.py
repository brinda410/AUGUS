"""Passages written on request, words beyond the bank, UK pronunciation, British spelling and bulk deletion."""

import pytest
from fastapi.testclient import TestClient

from app import llm, vocab
from app.main import app
from app.reading import generate as writer
from app.reading.scoring import canonical, normalise
from app.speech import transcriber as transcriber_module
from app.speech.transcriber import Transcription

from .test_api import WEBM_HEADER, signup
from .test_reading_words import words_for

DICT = [{
    "word": "meticulous",
    "phonetics": [{"text": "/məˈtɪk.jʊ.ləs/", "audio": "https://api.dictionaryapi.dev/media/pronunciations/en/meticulous-uk.mp3"},
                  {"text": "/məˈtɪk.jə.ləs/", "audio": "https://api.dictionaryapi.dev/media/pronunciations/en/meticulous-us.mp3"}],
    "meanings": [{"partOfSpeech": "adjective", "definitions": [{"definition": "Showing great attention to detail.",
                                                               "example": "She was meticulous about her notes."}]}],
}]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(vocab, "_dictionary", lambda term: [{**DICT[0], "word": term}])
    monkeypatch.setattr(llm, "generate", lambda prompt, schema: None)


@pytest.fixture
def client(monkeypatch):
    def fake(self, path):
        ws = words_for("Rain is tapping on the glass, soft and slow, it will not pass.")
        return Transcription(text=" ".join(w.text for w in ws), words=ws, duration_s=ws[-1].end + 0.5)

    monkeypatch.setattr(transcriber_module.Transcriber, "transcribe", fake)
    return signup(TestClient(app))


# ------------------------------------------------------------------ British spelling


@pytest.mark.parametrize(("uk", "us"), [("colour", "color"), ("organised", "organized"), ("centres", "centers"), ("travelling", "traveling"),
                                        ("analyse", "analyze"), ("neighbourhood", "neighborhood"), ("learnt", "learned"), ("programme", "program")])
def test_british_and_american_spellings_match(uk, us):
    assert canonical(uk) == canonical(us)


def test_spelling_rules_do_not_merge_different_words():
    assert len({canonical(w) for w in ["four", "for", "hour", "here", "her", "filled", "filed"]}) == 7
    assert normalise("My favourite colour") == normalise("my favorite color")


# ------------------------------------------------------------------ passages on request


@pytest.mark.parametrize(("request_text", "kind"), [("a poem about the sea", "poem"), ("tell me a funny story", "story"),
                                                    ("a conversation at a hotel", "dialogue"), ("news about electric cars", "article")])
def test_kind_detection(request_text, kind):
    assert writer.detect_kind(request_text) == kind


def test_library_pieces_fit_their_level_and_rules():
    for piece in writer.LIBRARY:
        assert writer.acceptable(piece["text"], piece["kind"], piece["level"]), piece["title"]


def test_generated_text_is_checked(monkeypatch):
    class Out:
        title, text = "Bad", "Only 3 words"

    monkeypatch.setattr(llm, "generate", lambda prompt, schema: Out())
    assert writer.generate("a poem about rain", "beginner", [])["source"] == "library"
    good = writer.LIBRARY[0]["text"]
    Out.text = "**" + good + "**"
    out = writer.generate("a poem about rain", "beginner", [])
    assert out["source"] == "gemini" and out["text"] == good and out["kind"] == "poem"


def test_write_read_and_delete_a_passage(client):
    res = client.post("/api/reading/generate", json={"request": "a poem about rain", "level": "beginner"})
    assert res.status_code == 201, res.text
    p = res.json()
    assert p["custom"] and p["kind"] == "poem" and p["source"] == "library" and p["id"].startswith("g-")
    assert client.get("/api/reading/passages").json()["custom"][0]["id"] == p["id"]
    a = client.post("/api/reading/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"passage_id": p["id"]})
    assert a.status_code == 201, a.text
    assert a.json()["title"] == p["title"] and a.json()["passage"]["custom"]
    other = signup(TestClient(app), email="other@example.com")
    assert other.post("/api/reading/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"passage_id": p["id"]}).status_code == 400
    assert client.delete(f"/api/reading/passages/{p['id']}").status_code == 204


# ------------------------------------------------------------------ words never run out, UK pronunciation


def test_level_adapts():
    assert vocab.target_level(0, 1.0) == "B1" and vocab.target_level(45, 1.2) == "B2" and vocab.target_level(45, 3.0) == "B1"
    assert vocab.target_level(500, 1.0) == "C1"


def test_new_words_are_validated():
    good = {"word": "frugal", "definition": "careful with money", "examples": ["I try to be frugal.", "Being frugal helps me save."]}
    assert vocab.valid_new_word(good, set())
    assert not vocab.valid_new_word(good, {"frugal"})
    assert not vocab.valid_new_word({**good, "examples": ["I save money.", "Being frugal helps."]}, set())


def test_words_continue_after_the_bank(client, monkeypatch):
    monkeypatch.setattr(vocab, "pick_daily", lambda seen, seed, count=5: [])
    body = client.get("/api/words/today").json()
    assert len(body["words"]) == 5 and body["more_available"]
    assert all(w["source"] == "dictionary" and w["definition"] for w in body["words"])
    assert body["words"][0]["ipa_uk"] == "/məˈtɪk.jʊ.ləs/"


def test_lookup_prefers_uk_pronunciation(client):
    body = client.get("/api/words/lookup", params={"q": "meticulous"}).json()
    assert body["ipa_uk"] == "/məˈtɪk.jʊ.ləs/" and body["has_uk_audio"] and not body["on_my_list"]
    assert body["audio_uk"].endswith("meticulous-uk.mp3")
    assert client.post("/api/words/meticulous/add").status_code == 201
    assert client.post("/api/words/meticulous/add").status_code == 409
    assert client.get("/api/words/lookup", params={"q": "meticulous"}).json()["on_my_list"]


# ------------------------------------------------------------------ storage


def test_bulk_delete_audio_then_everything(client):
    for _ in range(2):
        client.post("/api/reading/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"passage_id": "b-morning"})
    usage = client.get("/api/recordings/usage").json()
    assert usage["reading"]["count"] == 2 and usage["reading"]["with_audio"] == 2 and usage["total_bytes"] > 0
    out = client.post("/api/recordings/delete", json={"kind": "reading", "mode": "audio"}).json()
    assert out["reading"] == 2 and out["bytes_freed"] > 0
    usage = client.get("/api/recordings/usage").json()
    assert usage["reading"]["count"] == 2 and usage["reading"]["with_audio"] == 0
    assert client.post("/api/recordings/delete", json={"kind": "reading", "mode": "everything", "older_than_days": 1}).json()["reading"] == 0
    assert client.post("/api/recordings/delete", json={"kind": "all", "mode": "everything"}).json()["reading"] == 2
    assert client.get("/api/reading/attempts").json() == []
