"""Learner model: Bayesian knowledge tracing (BKT) per speaking sub-skill.

Every analysed answer yields observations: for each sub-skill, did the answer show it
(correct) or not (incorrect)? BKT (Corbett & Anderson, 1995) keeps P(mastered) per skill
and updates it with each observation:

    posterior  = P(L) * P(obs | mastered) / P(obs)
    P(L)next   = posterior + (1 - posterior) * P(T)

with slip P(S), guess P(G) and learning rate P(T). The coach picks the skills with the
lowest mastery for today's drills. `evals/learner_eval.py` checks next-observation
prediction accuracy against a majority baseline on simulated learners.
"""

from dataclasses import dataclass

P_INIT = 0.35
P_LEARN = 0.12
P_SLIP = 0.10
P_GUESS = 0.20
MASTERED = 0.85


@dataclass(frozen=True)
class Skill:
    key: str
    label: str
    criterion: str  # fluency | lexical | grammar | pronunciation
    description: str


SKILLS: dict[str, Skill] = {s.key: s for s in [
    Skill("fillers", "Few fillers", "fluency", "Fewer than 4 'um/uh' per minute"),
    Skill("long_pauses", "No long hesitations", "fluency", "At most 1 pause over a second per minute"),
    Skill("speech_rate", "Natural pace", "fluency", "Speaking at 110 words per minute or more"),
    Skill("runs", "Longer runs of speech", "fluency", "On average 6+ words between pauses"),
    Skill("linking", "Range of linking devices", "fluency", "Linking words of 3+ kinds (contrast, cause, example...)"),
    Skill("relevance", "Answering the question", "fluency", "Answer stays on topic"),
    Skill("cue_card", "Covering the cue card", "fluency", "All Part 2 points covered"),
    Skill("lexical_diversity", "Varied vocabulary", "lexical", "Lexical diversity (MTLD) of 50+"),
    Skill("less_common", "Less common words", "lexical", "6%+ of content words are less common"),
    Skill("complex_grammar", "Complex structures", "grammar", "3+ kinds of complex structure in one answer"),
    Skill("grammar_accuracy", "Grammar accuracy", "grammar", "Under 2 errors per 100 words"),
    Skill("verb_tense", "Verb tenses", "grammar", "No tense errors"),
    Skill("article", "Articles", "grammar", "No article errors (a / an / the)"),
    Skill("subject_verb_agreement", "Subject-verb agreement", "grammar", "No agreement errors"),
    Skill("preposition", "Prepositions", "grammar", "No preposition errors"),
    Skill("clarity", "Clear words", "pronunciation", "Under 5% of words unclear to the recogniser"),
    Skill("intonation", "Lively intonation", "pronunciation", "Pitch varies (not monotone)"),
]}


def observations(metrics: dict, feedback: dict | None, part: int) -> dict[str, bool]:
    """Turn one analysed answer into skill observations (True = skill shown)."""
    obs: dict[str, bool] = {}
    if metrics.get("word_count", 0) < 25:
        return obs
    minutes = max(metrics.get("speaking_time_s", 0) / 60, 0.1)
    obs["fillers"] = metrics.get("fillers_per_min", 0) < 4
    obs["long_pauses"] = metrics.get("long_pause_count", 0) / minutes <= 1
    obs["speech_rate"] = metrics.get("speech_rate_wpm", 0) >= 110
    obs["runs"] = metrics.get("mean_length_of_run", 0) >= 6
    if "linking_types_used" in metrics:
        obs["linking"] = metrics["linking_types_used"] >= 3
    if metrics.get("relevance"):
        obs["relevance"] = metrics["relevance"] == "on_topic"
    coverage = metrics.get("cue_card_coverage") or []
    if part == 2 and coverage:
        obs["cue_card"] = all(c["covered"] for c in coverage)
    obs["lexical_diversity"] = metrics.get("lexical_diversity_mtld", 0) >= 50
    obs["less_common"] = metrics.get("less_common_share", 0) >= 0.06
    if "complex_types_used" in metrics:
        obs["complex_grammar"] = metrics["complex_types_used"] >= 3
    obs["clarity"] = metrics.get("unclear_share", 1) < 0.05
    if metrics.get("pitch_variation_st"):
        obs["intonation"] = not metrics.get("monotone", False)
    if feedback:
        errors = feedback.get("grammar", [])
        obs["grammar_accuracy"] = 100 * len(errors) / max(metrics["word_count"], 1) < 2
        types = {e["error_type"] for e in errors}
        for key in ("verb_tense", "article", "subject_verb_agreement", "preposition"):
            obs[key] = key not in types
    return obs


def bkt_update(p_mastery: float, correct: bool, p_learn: float = P_LEARN, p_slip: float = P_SLIP, p_guess: float = P_GUESS) -> float:
    if correct:
        num = p_mastery * (1 - p_slip)
        den = num + (1 - p_mastery) * p_guess
    else:
        num = p_mastery * p_slip
        den = num + (1 - p_mastery) * (1 - p_guess)
    posterior = num / den if den else p_mastery
    return posterior + (1 - posterior) * p_learn


def predict_correct(p_mastery: float, p_slip: float = P_SLIP, p_guess: float = P_GUESS) -> float:
    return p_mastery * (1 - p_slip) + (1 - p_mastery) * p_guess
