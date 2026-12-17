"""API tests. The speech model is replaced with a fake so tests run offline and fast."""

import pytest
from fastapi.testclient import TestClient

from app.analysis.fluency import Word
from app.main import app
from app.speech import transcriber as transcriber_module
from app.speech.transcriber import Transcription

WEBM_HEADER = b"\x1a\x45\xdf\xa3" + b"\x00" * 2000
PASSWORD = "correct horse battery"

SPOKEN = ["um", "well", "I", "think", "my", "hometown", "is", "a", "really", "lively", "place", "because", "there", "are", "lots", "of", "markets", "and", "uh", "people", "love", "meeting", "their", "friends", "in", "the", "evening", "near", "the", "river", "and", "the", "food", "is", "absolutely", "delicious", "so", "I", "would", "recommend", "visiting", "during", "the", "festival", "season", "although", "it", "has", "become", "more", "crowded", "since", "the", "new", "bridge", "was", "built"]


def _fake_transcribe(self, path):
    words, t = [], 0.4
    for i, token in enumerate(SPOKEN):
        gap = 1.2 if i == 10 else 0.05
        words.append(Word(token, t, t + 0.3, 0.9))
        t += 0.3 + gap
    return Transcription(text=" ".join(SPOKEN), words=words, duration_s=t + 0.5)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(transcriber_module.Transcriber, "transcribe", _fake_transcribe)
    return TestClient(app)


def signup(client: TestClient, email="learner@example.com", name="Asha") -> TestClient:
    res = client.post("/api/auth/register", json={"email": email, "name": name, "password": PASSWORD})
    assert res.status_code == 201, res.text
    client.headers["X-CSRF-Token"] = res.json()["csrf_token"]
    return client


def upload(client, question_id="p1-1-1", **data):
    return client.post("/api/attempts", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}, data={"question_id": question_id, **data})


def test_health_and_security_headers(client):
    res = client.get("/api/health")
    body = res.json()
    assert body["status"] == "ok" and body["feedback"]["enabled"] is False
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in res.headers["Content-Security-Policy"]
    assert res.headers["X-Request-ID"]


def test_questions_are_public(client):
    part2 = client.get("/api/questions", params={"part": 2}).json()
    assert part2 and all(q["part"] == 2 and q["bullets"] for q in part2)
    follow = client.get("/api/questions", params={"follow_up_of": part2[0]["id"]}).json()
    assert follow and all(q["part"] == 3 for q in follow)


def test_learner_routes_require_sign_in(client):
    for method, path in [("get", "/api/attempts"), ("get", "/api/progress"), ("get", "/api/coach/plan"), ("get", "/api/review/due")]:
        assert getattr(client, method)(path).status_code == 401
    assert upload(client).status_code == 401


def test_full_attempt_flow(client):
    signup(client)
    session = client.post("/api/sessions", json={"kind": "daily"}).json()
    res = upload(client, session_id=session["id"])
    assert res.status_code == 201, res.text
    attempt = res.json()
    m = attempt["metrics"]
    assert m["filler_count"] == 2 and m["long_pause_count"] == 1
    assert m["linking_types_used"] >= 2  # because, although, so...
    assert m["complex_types_used"] >= 1
    assert m["pronunciation_score"] is None  # no model file in tests: falls back to the proxy
    assert attempt["bands"]["version"] == "v1-features"
    assert attempt["bands"]["grammar"]["confidence"] == "low"  # range only, no language check
    assert attempt["learner"]["skills_observed"] > 0

    assert client.get(f"/api/attempts/{attempt['id']}").status_code == 200
    assert client.get(f"/api/attempts/{attempt['id']}/audio").status_code == 200
    assert client.get(f"/api/sessions/{session['id']}").json()["attempts"][0]["id"] == attempt["id"]

    retry = client.post(
        f"/api/attempts/{attempt['id']}/retry",
        files={"audio": ("r.webm", WEBM_HEADER, "audio/webm")},
        data={"target": " ".join(SPOKEN[:5]), "must_include": "hometown"},
    ).json()
    assert "match" in retry

    progress = client.get("/api/progress").json()
    assert progress["totals"]["answers"] == 1 and progress["totals"]["streak_days"] == 1
    assert any(s["mastery"] is not None for s in progress["skills"])

    plan = client.get("/api/coach/plan").json()
    assert [s["key"] for s in plan["steps"]] == ["warmup", "long_turn", "drills", "review"]
    assert plan["steps"][2]["drills"]

    assert client.delete(f"/api/attempts/{attempt['id']}").status_code == 204
    assert client.get(f"/api/attempts/{attempt['id']}").status_code == 404


def test_users_cannot_see_each_others_data(client, monkeypatch):
    signup(client, "a@example.com")
    attempt_id = upload(client).json()["id"]
    other = TestClient(app)
    signup(other, "b@example.com")
    assert other.get(f"/api/attempts/{attempt_id}").status_code == 404
    assert other.get(f"/api/attempts/{attempt_id}/audio").status_code == 404
    assert other.delete(f"/api/attempts/{attempt_id}").status_code == 404
    assert other.get("/api/attempts").json() == []
    assert client.get(f"/api/attempts/{attempt_id}").status_code == 200


def test_rejects_non_audio_and_unknown_question(client):
    signup(client)
    bad = client.post("/api/attempts", files={"audio": ("a.txt", b"hello" * 400, "text/plain")}, data={"question_id": "p1-0-0"})
    assert bad.status_code == 415
    assert upload(client, question_id="nope").status_code == 400


def test_delete_all_data_and_export(client):
    signup(client)
    upload(client)
    export = client.get("/api/me/export")
    assert export.status_code == 200 and len(export.json()["answers"]) == 1
    assert "password_hash" not in export.text
    assert client.delete("/api/data").status_code == 204
    assert client.get("/api/attempts").json() == []


def test_review_cards_can_be_graded(client):
    signup(client)
    from sqlmodel import Session, select

    from app.db import ReviewCard, User, get_engine

    with Session(get_engine()) as db:
        user = db.exec(select(User)).first()
        db.add(ReviewCard(user_id=user.id, kind="grammar", front="he go", back="he goes", fsrs={}))
        db.commit()
    due = client.get("/api/review/due").json()
    assert due["total_cards"] == 1
    card_id = due["cards"][0]["id"]
    graded = client.post(f"/api/review/{card_id}", json={"rating": 3}).json()
    assert graded["reviews"] == 1
    assert client.get("/api/review/due").json()["cards"] == []  # scheduled into the future


def test_mock_test_runs_through_the_examiner(client):
    signup(client)
    start = client.post("/api/mock").json()
    sid = start["session_id"]
    assert start["step"]["part"] == 1 and "first part" in start["script"]
    parts_seen = [1]
    for _ in range(20):
        res = client.post(f"/api/mock/{sid}/answer", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")})
        assert res.status_code == 200, res.text
        body = res.json()
        if body["finished"]:
            break
        parts_seen.append(body["step"]["part"])
    assert body["finished"]
    assert parts_seen == sorted(parts_seen) and set(parts_seen) == {1, 2, 3}
    report = client.get(f"/api/sessions/{sid}").json()
    assert len(report["attempts"]) == len(parts_seen)
    assert client.post(f"/api/mock/{sid}/answer", files={"audio": ("a.webm", WEBM_HEADER, "audio/webm")}).status_code == 400


def test_demo_account(client):
    res = client.post("/api/auth/demo")
    assert res.status_code == 201
    assert res.json()["user"]["is_demo"] is True
    client.headers["X-CSRF-Token"] = res.json()["csrf_token"]
    assert client.get("/api/progress").status_code == 200
    assert client.post("/api/auth/password", json={"current_password": "x", "new_password": "y" * 12}).status_code == 403
