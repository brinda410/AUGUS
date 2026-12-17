"""Read-aloud practice and daily words: scorer unit tests and API tests."""

import pytest
from fastapi.testclient import TestClient

from app import vocab
from app.analysis.fluency import Word
from app.main import app
from app.reading.passages import LEVELS, PASSAGES
from app.reading.scoring import align, normalise, score_reading
from app.speech import transcriber as transcriber_module
from app.speech.transcriber import Transcription

from .test_api import WEBM_HEADER, signup

PASSAGE = PASSAGES["b-morning"]


def words_for(text: str, gap: float = 0.08, prob: float = 0.95, pause_after: tuple[int, ...] = ()) -> list[Word]:
    out, t = [], 0.3
    for i, w in enumerate(text.split()):
        out.append(Word(w, t, t + 0.28, prob))
        t += 0.28 + gap + (0.35 if w[-1] in ",." else 0) + (0.9 if i in pause_after else 0)
    return out


# ------------------------------------------------------------------ scorer


def test_normalise_handles_numbers_and_spelling():
    assert normalise("At 7, I travelled.") == ["at", "seven", "i", "traveled"]
    assert normalise("It's 21") == ["it's", "twenty", "one"]


def test_alignment_ops():
    ops = align(["the", "bus", "comes", "at", "eight"], ["the", "um", "bus", "come", "at"])
    kinds = [o[0] for o in ops]
    assert kinds.count("ok") == 3 and kinds.count("sub") == 1 and kinds.count("del") == 1 and kinds.count("ins") == 1


def test_perfect_reading_scores_high():
    r = score_reading(PASSAGE, words_for(PASSAGE.text), {"pitch_variation_st": 4.5})
    assert r["accuracy"] == 1.0 and r["counts"]["misread"] == 0 and r["counts"]["skipped"] == 0
    assert r["overall"] >= 90 and r["verdict"].startswith("Excellent")


def test_errors_are_detected_and_explained():
    said = PASSAGE.text.replace("seven", "eleven").replace("drink a glass", "drink uh a glass").replace("The bus comes at eight.", "")
    r = score_reading(PASSAGE, words_for(said, pause_after=(3,)), {"pitch_variation_st": 1.0})
    assert r["misread"] == [{"word": "seven", "heard": "eleven"}]
    assert r["skipped"] == ["The", "bus", "comes", "at", "eight"]
    assert r["counts"]["fillers"] == 1 and r["counts"]["mid_phrase_pauses"] == 1
    areas = {t["area"] for t in r["suggestions"]}
    assert {"accuracy", "phrasing", "expression"} <= areas
    assert r["overall"] < 90


def test_low_confidence_words_are_unclear_not_wrong():
    r = score_reading(PASSAGE, words_for(PASSAGE.text, prob=0.4))
    assert r["accuracy"] == 1.0 and r["counts"]["unclear"] == r["counts"]["words"] and r["scores"]["clarity"] == 0


def test_compound_words_are_not_errors():
    r = score_reading(PASSAGE, words_for(PASSAGE.text.replace("every day", "everyday")))
    assert r["accuracy"] == 1.0


def test_every_passage_has_a_level_and_reads_cleanly():
    for p in PASSAGES.values():
        assert p.level in LEVELS
        assert score_reading(p, words_for(p.text))["accuracy"] == 1.0


# ------------------------------------------------------------------ vocabulary


def test_word_bank_is_complete():
    bank = vocab.bank()
    assert len(bank) >= 100
    for w in bank.values():
        assert w["definition"] and len(w["examples"]) == 2 and w["level"] in vocab.LEVEL_ORDER
        assert all(vocab.uses_word(ex, w["word"]) for ex in w["examples"]), w["word"]


def test_sentence_check():
    entry = vocab.bank()["commute"]
    assert vocab.check_sentence(entry, "My brother commutes to the city every single day.")["ok"]
    assert not vocab.check_sentence(entry, "I travel to work.")["ok"]
    assert not vocab.check_sentence(entry, entry["examples"][0])["ok"]


# ------------------------------------------------------------------ API


@pytest.fixture
def client(monkeypatch):
    def fake(self, path):
        ws = words_for(PASSAGE.text.replace("seven", "eleven"))
        return Transcription(text=" ".join(w.text for w in ws), words=ws, duration_s=ws[-1].end + 0.5)

    monkeypatch.setattr(transcriber_module.Transcriber, "transcribe", fake)
    return TestClient(app)


def test_reading_flow(client):
    assert client.get("/api/reading/passages").status_code == 401
    signup(client)
    listing = client.get("/api/reading/passages").json()
    assert len(listing["levels"]) == 4 and listing["recommended"] == listing["passages"][0]["id"]
    res = client.post("/api/reading/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"passage_id": "b-morning"})
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["result"]["misread"] == [{"word": "seven", "heard": "eleven"}] and body["cards_added"] == 1
    assert client.get("/api/reading/passages").json()["passages"][0]["attempts"] == 1
    assert client.get(f"/api/reading/attempts/{body['id']}").json()["passage"]["id"] == "b-morning"
    assert client.delete(f"/api/reading/attempts/{body['id']}").status_code == 204
    assert client.get("/api/reading/attempts").json() == []


def test_reading_is_private(client):
    signup(client)
    a = client.post("/api/reading/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"passage_id": "b-morning"}).json()
    other = signup(TestClient(app), email="other@example.com")
    assert other.get(f"/api/reading/attempts/{a['id']}").status_code == 404


def test_daily_words_flow(client):
    signup(client)
    today = client.get("/api/words/today").json()
    assert len(today["words"]) == 5 and today["stats"]["learnt"] == 0
    assert client.get("/api/words/today").json()["words"] == today["words"]  # stable within a day
    assert client.post("/api/words/more").status_code == 409  # learn today's first
    first = today["words"][0]["word"]
    bad = client.post(f"/api/words/{first}/practice", json={"sentence": "This sentence lacks it entirely, sadly."}).json()
    assert bad["check"]["ok"] is False and bad["stats"]["learnt"] == 0
    for w in today["words"]:
        res = client.post(f"/api/words/{w['word']}/practice", json={"sentence": f"Yesterday I wrote about {w['word']} in my own diary."})
        assert res.json()["check"]["ok"], (w["word"], res.json())
    stats = client.get("/api/words/today").json()["stats"]
    assert stats["learnt"] == 5 and stats["learnt_today"] == 5 and stats["streak_days"] == 1
    more = client.post("/api/words/more")
    assert more.status_code == 200 and len(more.json()["words"]) == 10
    assert len(client.get("/api/words/learnt").json()) == 5
    assert client.get("/api/review/due").json()  # learnt words become review cards (due tomorrow, listed)
    assert client.post("/api/words/notaword/practice", json={"sentence": "x"}).status_code == 404


def test_lookup_uses_word_bank_offline(client):
    signup(client)
    res = client.get("/api/words/lookup", params={"q": "hectic"})
    assert res.status_code == 200 and res.json()["source"] == "augus"
    assert client.get("/api/words/lookup", params={"q": "<script>"}).status_code == 404


# ------------------------------------------------------------------ learning path


def test_learning_path_moves_with_practice(client):
    signup(client)
    empty = client.get("/api/path").json()
    assert empty["score"] == 0 and empty["current_stage"] == "foundations" and len(empty["stages"]) == 6
    client.post("/api/reading/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"passage_id": "b-morning"})
    for w in client.get("/api/words/today").json()["words"]:
        client.post(f"/api/words/{w['word']}/practice", json={"sentence": f"Yesterday I wrote about {w['word']} in my own diary."})
    after = client.get("/api/path").json()
    foundations = after["stages"][0]
    goals = {g["key"]: g for g in foundations["goals"]}
    assert goals["words_10"]["current"] == 5 and goals["read_beginner"]["current"] == 1
    assert 0 < after["score"] < 15 and after["next"]


def test_path_score_is_bounded():
    from app.learner.path import Facts, learning_path

    maxed = Facts(
        answers_by_part={1: 50, 2: 50, 3: 50}, recent_overall=[9.0] * 5, recent_fluency=[9.0] * 5,
        reading_best={f"p{i}": 100 for i in range(12)}, passage_levels={f"p{i}": lv for i, lv in enumerate(["beginner"] * 3 + ["intermediate"] * 3 + ["upper"] * 3 + ["advanced"] * 3)},
        words_learnt=200, mock_overall=[8.0, 8.0], reviews_done=100, mastery={f"s{i}": 0.95 for i in range(17)},
    )
    result = learning_path(maxed)
    assert result["score"] == 100 and all(s["done"] for s in result["stages"])
