"""Grammatical range: which complex structures the speaker attempted.

IELTS Grammatical Range and Accuracy rewards "a range of complex structures". These
pattern rules detect common ones in spoken English. They measure *range* (what was
attempted); *accuracy* (errors) comes from the language check.
"""

import re

from .text import tokens

_PATTERNS: dict[str, re.Pattern[str]] = {
    "conditional": re.compile(r"\b(if|unless)\b .{2,60}?\b(would|will|could|might|can|won't|wouldn't|can't|couldn't|'d|'ll)\b|\bwould have\b|\bif i were\b"),
    "relative_clause": re.compile(r"\b(\w+) (who|which|whose|whom|where) \w+|\bthat (is|was|are|were|has|have|had) \w+"),
    "passive": re.compile(r"\b(is|are|was|were|been|being|be|get|got)\s+(\w+ly\s+)?(\w+ed|built|made|known|given|taken|seen|done|written|told|held|kept|born|brought|bought|taught|thought|found|left|chosen|spoken|grown|shown)\b"),
    # "would/could/should have done" is a modal perfect, not present perfect
    "present_perfect": re.compile(r"(?<!would )(?<!could )(?<!should )(?<!might )(?<!must )\b(have|has|'ve|'s)\s+(\w+ly\s+)?(been|\w+ed|done|seen|made|gone|had|taken|known|become|grown|got|gotten|met|found|left|kept|lived|visited|learned|learnt|started|changed)\b"),
    "past_simple": re.compile(r"\b(was|were|went|did|had|saw|made|took|came|got|said|thought|felt|told|became|grew|lived|moved|visited|started|played|used to)\b"),
    "future": re.compile(r"\b(will|'ll|going to|gonna|plan to|hope to|would like to)\b"),
    "modal": re.compile(r"\b(should|could|might|must|may|ought to|have to|has to|had to)\b"),
    "comparative": re.compile(r"\b(more|less|better|worse|\w+er) than\b|\bthe (most|least|best|worst)\b|\bas \w+ as\b"),
    "gerund_infinitive": re.compile(r"\b(enjoy|like|love|hate|prefer|avoid|consider|stop|start|keep|mind)\s+\w+ing\b|\b(want|decide|hope|plan|try|need|learn|manage|seem)\s+to\s+\w+"),
    "subordinate_clause": re.compile(r"\b(because|although|though|when|while|whereas|since|as soon as|until|unless|so that|even though|whenever)\b"),
}

_LABELS = {
    "conditional": "Conditionals",
    "relative_clause": "Relative clauses",
    "passive": "Passive voice",
    "present_perfect": "Present perfect",
    "past_simple": "Past tenses",
    "future": "Future forms",
    "modal": "Modal verbs",
    "comparative": "Comparatives",
    "gerund_infinitive": "Verb patterns (-ing / to)",
    "subordinate_clause": "Subordinate clauses",
}

COMPLEX = {"conditional", "relative_clause", "passive", "present_perfect", "subordinate_clause"}


def grammar_range_metrics(transcript: str) -> dict:
    text = " ".join(tokens(transcript))
    found = {}
    for name, pattern in _PATTERNS.items():
        count = len(pattern.findall(text))
        if count:
            found[name] = count
    complex_used = sorted(k for k in found if k in COMPLEX)
    return {
        "structures": [{"key": k, "label": _LABELS[k], "count": v} for k, v in sorted(found.items(), key=lambda kv: -kv[1])],
        "structure_types_used": len(found),
        "complex_types_used": len(complex_used),
        "complex_structures": complex_used,
        "missing_complex": sorted(COMPLEX - set(complex_used)),
    }
