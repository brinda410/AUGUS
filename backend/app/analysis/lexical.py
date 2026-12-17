"""Vocabulary measurements: lexical diversity (MTLD) and use of less common words (word frequency)."""

from wordfreq import zipf_frequency

from .text import FILLERS, tokens

# Zipf scale: 7 ≈ "the", 4 ≈ once per million words. Below 4 counts as less common.
LESS_COMMON_ZIPF = 4.0
MTLD_THRESHOLD = 0.72

# Function words are never counted as "less common" even if rare in some corpora.
_STOP = set(
    ["a", "an", "the", "and", "or", "but", "if", "so", "because", "as", "of", "to", "in", "on", "at", "by", "for", "with", "from", "about", "into", "over", "after", "before", "i", "you", "he", "she", "it", "we", "they", "me", "him", "her", "us", "them", "my", "your", "his", "its", "our", "their", "this", "that", "these", "those", "is", "am", "are", "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did", "not", "no", "yes", "can", "could", "will", "would", "should", "may", "might", "must", "very", "really", "just", "also", "too", "then", "than", "there", "here", "what", "which", "who", "whom", "whose", "when", "where", "why", "how"]
)


def _mtld_pass(words: list[str]) -> float:
    factors, types, count = 0.0, set(), 0
    for word in words:
        count += 1
        types.add(word)
        if len(types) / count <= MTLD_THRESHOLD:
            factors += 1
            types, count = set(), 0
    if count:
        ttr = len(types) / count
        factors += (1 - ttr) / (1 - MTLD_THRESHOLD)
    return len(words) / factors if factors else float(len(words))


def mtld(words: list[str]) -> float:
    """Measure of Textual Lexical Diversity (McCarthy & Jarvis, 2010), averaged over both directions."""
    if len(words) < 10:
        return 0.0
    return (_mtld_pass(words) + _mtld_pass(list(reversed(words)))) / 2


def lexical_metrics(transcript: str) -> dict:
    words = [w for w in tokens(transcript) if w not in FILLERS]
    content = [w for w in words if w not in _STOP and len(w) > 2]
    less_common = sorted({w for w in content if zipf_frequency(w, "en") < LESS_COMMON_ZIPF})
    return {
        "lexical_diversity_mtld": round(mtld(words), 1),
        "unique_words": len(set(words)),
        "less_common_words": less_common,
        "less_common_share": round(len([w for w in content if w in less_common]) / len(content), 3) if content else 0.0,
    }
