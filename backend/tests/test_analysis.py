from app.analysis.bands import MIN_WORDS, estimate_bands
from app.analysis.clarity import clarity_metrics
from app.analysis.feedback import (
    Coherence,
    Feedback,
    GrammarIssue,
    VocabSuggestion,
    _filter_by_evidence,
)
from app.analysis.fluency import Word, fluency_metrics
from app.analysis.lexical import lexical_metrics, mtld
from app.analysis.retry import compare
from app.analysis.text import contains_phrase


def _words(spec):
    """spec: list of (text, start, end[, probability])."""
    return [Word(*item) for item in spec]


def test_fluency_counts_pauses_fillers_and_repetitions():
    words = _words([
        ("I", 0.5, 0.6), ("think", 0.6, 0.9), ("um", 1.2, 1.5),      # 0.3 s pause before um
        ("the", 2.8, 2.9), ("the", 2.9, 3.0), ("city", 3.0, 3.4),   # 1.3 s long pause, repetition
    ])
    m = fluency_metrics(words, total_duration_s=4.0)
    assert m["word_count"] == 5
    assert m["filler_count"] == 1
    assert m["pause_count"] == 2
    assert m["long_pause_count"] == 1
    assert m["repetition_count"] == 1
    assert m["start_delay_s"] == 0.5
    assert m["pauses"][1]["duration"] == 1.3


def test_fluency_empty_answer():
    m = fluency_metrics([], total_duration_s=3.0)
    assert m["word_count"] == 0 and m["speech_rate_wpm"] == 0.0


def test_mtld_rewards_variety():
    repetitive = ("good good nice good nice good " * 10).split()
    varied = ["my", "hometown", "sits", "beside", "a", "wide", "river", "where", "fishermen", "sell", "their", "morning", "catch", "near", "crowded", "markets", "every", "weekend"] * 2
    assert mtld(varied) > mtld(repetitive)
    assert mtld(["short"]) == 0.0


def test_lexical_less_common_words():
    m = lexical_metrics("Um the city is bustling and the architecture is breathtaking, um, really nice.")
    assert "breathtaking" in m["less_common_words"]
    assert "nice" not in m["less_common_words"]
    assert "um" not in m["less_common_words"]


def test_clarity_flags_low_confidence_words():
    words = _words([("hello", 0, 0.4, 0.95), ("wether", 0.4, 0.8, 0.3), ("um", 0.8, 1.0, 0.2)])
    m = clarity_metrics(words)
    assert m["unclear_words"] == ["wether"]
    assert m["unclear_share"] == 0.5


def _metrics(**overrides):
    base = {
        "word_count": 120, "speaking_time_s": 60.0, "speech_rate_wpm": 120.0, "mean_length_of_run": 7.0,
        "fillers_per_min": 3.0, "long_pause_count": 1, "lexical_diversity_mtld": 55.0,
        "less_common_share": 0.08, "mean_word_confidence": 0.9, "unclear_share": 0.04,
    }
    return {**base, **overrides}


def test_bands_need_enough_words():
    result = estimate_bands(_metrics(word_count=MIN_WORDS - 1), None)
    assert result["fluency"] is None and "too short" in result["reason"]


def test_bands_are_monotonic_in_fluency_signals():
    slow = estimate_bands(_metrics(speech_rate_wpm=70, mean_length_of_run=3, fillers_per_min=10), None)
    fast = estimate_bands(_metrics(speech_rate_wpm=150, mean_length_of_run=11, fillers_per_min=1), None)
    assert fast["fluency"]["mid"] > slow["fluency"]["mid"]
    assert slow["grammar"] is None  # grammar needs the language check
    assert fast["calibrated"] is False


def test_bands_ranges_are_half_bands():
    r = estimate_bands(_metrics(), None)["fluency"]
    assert r["high"] - r["low"] == 1.0
    assert (r["mid"] * 2) == int(r["mid"] * 2)


def test_evidence_filter_drops_invented_quotes():
    fb = Feedback(
        grammar=[
            GrammarIssue(quote="he go to school", correction="he goes", corrected_sentence="He goes to school.", error_type="subject_verb_agreement", explanation="Third person singular takes -s."),
            GrammarIssue(quote="she have been", correction="she has been", corrected_sentence="She has been.", error_type="subject_verb_agreement", explanation="x"),
        ],
        vocabulary=[VocabSuggestion(quote="very big", better="enormous", why="More precise.")],
        coherence=Coherence(relevance="on_topic", linking_words_used=[], notes=[]),
        rewrite="", rewrite_changes=[], tips=[],
    )
    kept, dropped = _filter_by_evidence(fb, "Um, he go to school in a very big building.")
    assert [g.quote for g in kept.grammar] == ["he go to school"]
    assert len(kept.vocabulary) == 1
    assert dropped == 1


def test_contains_phrase_ignores_case_and_punctuation():
    assert contains_phrase("Well, I Go there often.", "i go there")
    assert not contains_phrase("I go there", "go here")


def test_retry_compare_passes_and_detects_missing_fix():
    ok = compare("He goes to school every day.", "um he goes to school every day", must_include="goes")
    assert ok["passed"] and ok["fix_present"]
    wrong = compare("He goes to school every day.", "he go to school every day", must_include="goes")
    assert not wrong["fix_present"] and not wrong["passed"]
    assert any(d["status"] == "missing" for d in wrong["diff"])
