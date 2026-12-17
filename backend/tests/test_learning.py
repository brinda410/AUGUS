"""Tests for the new analysis stages, learner model, review scheduler, coach and examiner."""

from datetime import UTC, datetime, timedelta

import numpy as np

from app.agents import examiner
from app.analysis.bands import cefr_from_band, estimate_bands
from app.analysis.coherence import linking_devices, relevance_label
from app.analysis.fluency import Word
from app.analysis.grammar_range import grammar_range_metrics
from app.analysis.pronunciation import (
    FEATURES,
    pronunciation_features,
    score_to_band,
    word_heatmap,
)
from app.analysis.prosody import prosody_metrics
from app.db import ReviewCard
from app.learner import coach, review, skills
from app.questions import QUESTIONS

# ------------------------------------------------------------------ prosody


def _tone(freqs, sr=16000, seconds=0.25):
    t = np.arange(int(sr * seconds)) / sr
    return np.concatenate([0.3 * np.sin(2 * np.pi * f * t) for f in freqs]).astype(np.float32)


def test_prosody_detects_monotone_versus_varied_pitch():
    flat = prosody_metrics(_tone([150] * 12))
    varied = prosody_metrics(_tone([110, 140, 180, 220, 160, 120, 200, 240, 130, 170, 210, 115]))
    assert flat["monotone"] is True and flat["pitch_variation_st"] < 1.0
    assert varied["monotone"] is False and varied["pitch_variation_st"] > 2.0
    assert varied["pitch_contour"]


def test_prosody_handles_silence_and_missing_audio():
    assert prosody_metrics(None)["pitch_variation_st"] == 0.0
    assert prosody_metrics(np.zeros(16000, dtype=np.float32))["monotone"] is False


# ------------------------------------------------------------------ pronunciation


def test_pronunciation_features_are_complete_and_ignore_fillers():
    words = [Word("um", 0, 0.2, 0.1), Word("hello", 0.3, 0.7, 0.95), Word("world", 0.8, 1.2, 0.45)]
    f = pronunciation_features(words, {"pitch_variation_st": 3.0})
    assert set(f) == set(FEATURES)
    assert f["n_words"] == 2 and f["conf_min"] == 0.45 and f["share_below_50"] == 0.5
    assert pronunciation_features([], {})["conf_mean"] == 0.0


def test_score_to_band_is_monotonic_and_bounded():
    bands = [score_to_band(s) for s in np.linspace(0, 10, 21)]
    assert bands == sorted(bands) and bands[0] == 3.0 and bands[-1] == 8.5


def test_word_heatmap_levels():
    heat = word_heatmap([Word("good", 0, 1, 0.9), Word("maybe", 1, 2, 0.6), Word("bad", 2, 3, 0.2), Word("uh", 3, 4, 0.1)])
    assert [h["level"] for h in heat] == ["good", "check", "unclear"]


# ------------------------------------------------------------------ coherence and grammar range


def test_linking_devices_by_type():
    found = linking_devices("First of all I love it because it is quiet. However, it is far. For example, the bus takes an hour.")
    assert {"sequencing", "cause_effect", "contrast", "example"} <= set(found["linking_by_type"])
    assert found["linking_types_used"] >= 4


def test_relevance_label_thresholds():
    assert relevance_label(0.9) == "on_topic" and relevance_label(0.55) == "partly_on_topic" and relevance_label(0.1) == "off_topic"


def test_grammar_range_detects_complex_structures():
    m = grammar_range_metrics("If I had more time, I would travel. The friend who helped me has lived abroad. The bridge was built in 1990.")
    assert {"conditional", "relative_clause", "present_perfect", "passive"} <= set(m["complex_structures"])
    simple = grammar_range_metrics("I like food. I eat rice. It is good.")
    assert simple["complex_types_used"] < m["complex_types_used"]


def test_bands_use_trained_pronunciation_score_when_present():
    base = {
        "word_count": 120, "speaking_time_s": 60.0, "speech_rate_wpm": 120.0, "mean_length_of_run": 7.0,
        "fillers_per_min": 3.0, "long_pause_count": 1, "lexical_diversity_mtld": 55.0, "less_common_share": 0.08,
        "mean_word_confidence": 0.9, "unclear_share": 0.04, "complex_types_used": 3, "linking_types_used": 3,
    }
    proxy = estimate_bands(base, None)["pronunciation"]
    model_hi = estimate_bands({**base, "pronunciation_score": 9.0}, None)["pronunciation"]
    model_lo = estimate_bands({**base, "pronunciation_score": 4.0}, None)["pronunciation"]
    assert proxy["confidence"] == "low" and model_hi["confidence"] == "medium"
    assert model_hi["mid"] > model_lo["mid"]
    monotone = estimate_bands({**base, "pronunciation_score": 9.0, "pitch_variation_st": 1.0, "monotone": True}, None)
    assert monotone["pronunciation"]["mid"] < model_hi["mid"]
    off = estimate_bands({**base, "relevance": "off_topic"}, None)["fluency"]["mid"]
    on = estimate_bands({**base, "relevance": "on_topic"}, None)["fluency"]["mid"]
    assert off < on


def test_cefr_mapping():
    assert [cefr_from_band(b) for b in (3.5, 4.5, 6.0, 7.5, 9.0)] == ["A2", "B1", "B2", "C1", "C2"]
    assert cefr_from_band(None) is None


# ------------------------------------------------------------------ learner model


def test_bkt_moves_towards_evidence():
    p = skills.P_INIT
    for _ in range(8):
        p = skills.bkt_update(p, True)
    assert p > skills.MASTERED
    q = skills.P_INIT
    for _ in range(3):
        q = skills.bkt_update(q, False)
    assert q < p and 0 < q < 1


def test_observations_from_metrics():
    metrics = {"word_count": 100, "speaking_time_s": 60, "fillers_per_min": 8, "long_pause_count": 0, "speech_rate_wpm": 130,
               "mean_length_of_run": 7, "lexical_diversity_mtld": 40, "less_common_share": 0.1, "unclear_share": 0.01,
               "linking_types_used": 4, "complex_types_used": 1}
    obs = skills.observations(metrics, {"grammar": [{"error_type": "article"}]}, part=1)
    assert obs["fillers"] is False and obs["speech_rate"] is True and obs["article"] is False and obs["verb_tense"] is True
    assert skills.observations({"word_count": 5}, None, 1) == {}


def test_fsrs_schedules_good_later_than_again():
    now = datetime.now(UTC)
    again = review.grade(ReviewCard(user_id="u", kind="grammar", front="a", back="b", fsrs={}), 1, now)
    good = review.grade(ReviewCard(user_id="u", kind="grammar", front="a", back="b", fsrs={}), 4, now)
    assert good.due > again.due and again.lapses == 1
    first_due = good.due
    later = review.grade(good, 3, first_due)  # grade() updates the card in place
    assert later.due - first_due > timedelta(days=1)


def test_cards_from_answer():
    feedback = {"grammar": [{"quote": "he go", "corrected_sentence": "He goes.", "error_type": "subject_verb_agreement", "explanation": "x"}],
                "vocabulary": [{"quote": "very big", "better": "enormous", "why": "y"}]}
    cards = review.cards_from_answer("u", "a", {"unclear_words": ["thirteen", "is"]}, feedback)
    assert [c.kind for c in cards] == ["grammar", "vocabulary", "pronunciation"]


def test_coach_plan_targets_weakest_skills():
    states = {"fillers": 0.1, "linking": 0.9, "article": 0.3, "clarity": 0.95}
    plan = coach.daily_plan(states, recent_topics=[], due_cards=4, unclear_words=["comfortable"], seed=1)
    drills = plan["steps"][2]["drills"]
    assert [d["skill"] for d in drills] == ["fillers", "article"]
    assert plan["steps"][3]["due_cards"] == 4


# ------------------------------------------------------------------ examiner agent


def test_examiner_follows_the_test_structure():
    state = examiner.start_test(seed=7)
    view = examiner.view(state)
    parts = [view["step"]["part"]]
    card = None
    while not view["finished"]:
        if view["step"]["part"] == 2:
            card = view["step"]["question_id"]
            assert view["step"]["prep_s"] == 60 and view["step"]["max_s"] == 120
        state = examiner.submit_answer(state, None, "word " * 80, 80, "on_topic")
        view = examiner.view(state)
        if not view["finished"]:
            parts.append(view["step"]["part"])
            if view["step"]["part"] == 3 and not view["step"].get("probe"):
                assert QUESTIONS[view["step"]["question_id"]].follow_up_of == card
    assert parts == sorted(parts) and parts.count(2) == 1 and parts.count(1) == 4
    assert view["script"].startswith("Thank you")


def test_examiner_probes_short_part3_answers_without_llm():
    state = examiner.start_test(seed=3)
    while examiner.view(state)["step"]["part"] != 3:
        state = examiner.submit_answer(state, None, "long answer " * 40, 80, "on_topic")
    before = len(state["steps"])
    state = examiner.submit_answer(state, None, "I don't know.", 3, "partly_on_topic")
    view = examiner.view(state)
    assert len(state["steps"]) == before + 1 and view["step"]["probe"] is True
    assert examiner.resolve_question(state, view["step"]["question_id"]).part == 3


def test_examiner_avoids_recent_topics():
    recent = sorted({q.topic for q in QUESTIONS.values() if q.part == 1})[:-2]
    state = examiner.start_test(seed=11, avoid_topics=recent)
    part1_topics = {s["topic"] for s in state["steps"] if s["part"] == 1}
    assert not part1_topics & set(recent)
