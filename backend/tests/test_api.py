"""API tests. The speech model is replaced with a fake so tests run offline and fast."""

from fastapi.testclient import TestClient

from app.analysis.fluency import Word
from app.main import app
from app.speech import transcriber as transcriber_module
from app.speech.transcriber import Transcription

WEBM_HEADER = b"\x1a\x45\xdf\xa3" + b"\x00" * 2000

SPOKEN = (
    "um well I think my hometown is a really lively place because there are lots of markets "
    "and uh people love meeting their friends in the evening near the river and the food is "
    "absolutely delicious so I would recommend visiting during the festival season"
).split()


def _fake_transcribe(self, path):
    words, t = [], 0.4
    for i, token in enumerate(SPOKEN):
        gap = 1.2 if i == 10 else 0.05
        words.append(Word(token, t, t + 0.3, 0.9))
        t += 0.3 + gap
    return Transcription(text=" ".join(SPOKEN), words=words, duration_s=t + 0.5)


def _client(monkeypatch):
    monkeypatch.setattr(transcriber_module.Transcriber, "transcribe", _fake_transcribe)
    return TestClient(app)


def test_health_reports_feedback_disabled_without_key(monkeypatch):
    client = _client(monkeypatch)
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["feedback"]["enabled"] is False
    assert client.get("/api/health").headers["X-Content-Type-Options"] == "nosniff"


def test_questions_by_part(monkeypatch):
    client = _client(monkeypatch)
    part2 = client.get("/api/questions", params={"part": 2}).json()
    assert part2 and all(q["part"] == 2 and q["bullets"] for q in part2)
    follow = client.get("/api/questions", params={"follow_up_of": part2[0]["id"]}).json()
    assert follow and all(q["part"] == 3 for q in follow)


def test_full_attempt_flow(monkeypatch):
    client = _client(monkeypatch)
    session = client.post("/api/sessions", json={"kind": "mock"}).json()
    res = client.post(
        "/api/attempts",
        files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")},
        data={"question_id": "p1-1-1", "session_id": session["id"]},
    )
    assert res.status_code == 201, res.text
    attempt = res.json()
    assert attempt["metrics"]["filler_count"] == 2
    assert attempt["metrics"]["long_pause_count"] == 1
    assert attempt["feedback_status"] == "disabled"
    assert attempt["bands"]["fluency"]["low"] < attempt["bands"]["fluency"]["high"]
    assert attempt["bands"]["grammar"] is None

    assert client.get(f"/api/attempts/{attempt['id']}").status_code == 200
    assert client.get(f"/api/attempts/{attempt['id']}/audio").status_code == 200
    assert len(client.get("/api/attempts").json()) == 1
    assert client.get(f"/api/sessions/{session['id']}").json()["attempts"][0]["id"] == attempt["id"]

    retry = client.post(
        f"/api/attempts/{attempt['id']}/retry",
        files={"audio": ("r.webm", WEBM_HEADER, "audio/webm")},
        data={"target": " ".join(SPOKEN[:5]), "must_include": "hometown"},
    ).json()
    assert "match" in retry

    progress = client.get("/api/progress").json()
    assert progress["totals"]["answers"] == 1 and progress["totals"]["streak_days"] == 1

    assert client.delete(f"/api/attempts/{attempt['id']}").status_code == 204
    assert client.get(f"/api/attempts/{attempt['id']}").status_code == 404


def test_rejects_non_audio_and_unknown_question(monkeypatch):
    client = _client(monkeypatch)
    bad = client.post("/api/attempts", files={"audio": ("a.txt", b"hello" * 400, "text/plain")}, data={"question_id": "p1-0-0"})
    assert bad.status_code == 415
    unknown = client.post("/api/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"question_id": "nope"})
    assert unknown.status_code == 400


def test_delete_all_data(monkeypatch):
    client = _client(monkeypatch)
    client.post("/api/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"question_id": "p1-0-0"})
    assert client.delete("/api/data").status_code == 204
    assert client.get("/api/attempts").json() == []
