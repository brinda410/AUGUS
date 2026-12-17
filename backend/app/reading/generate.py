"""Reading passages written on request: "a poem about the sea", "a funny story", "a news report on AI".

With a Gemini key the passage is written for the learner's level, in British English, and checked
before use: length for the level, plain words only (no digits, lists or markdown). Without a key,
or when the answer fails the checks, the closest piece from a small built-in library is used.
"""

import re

from pydantic import BaseModel, Field

from .. import llm
from .passages import LEVELS

KINDS = {
    "poem": ("poem", "poetry", "verse", "rhyme", "sonnet", "haiku", "limerick"),
    "story": ("story", "tale", "fable", "fairy", "narrative", "adventure", "mystery"),
    "dialogue": ("dialogue", "conversation", "chat", "interview", "talk between", "role play"),
    "article": ("article", "news", "report", "essay", "blog", "review", "explain", "facts"),
    "speech": ("speech", "toast", "presentation", "talk to", "announcement", "motivational"),
    "letter": ("letter", "email", "note to", "postcard", "message"),
}
WORDS_FOR_LEVEL = {"beginner": (55, 90), "intermediate": (80, 130), "upper": (110, 170), "advanced": (140, 220)}
LEVEL_GUIDE = {
    "beginner": "CEFR A2: short sentences, everyday words, present and past simple, no idioms.",
    "intermediate": "CEFR B1: clear sentences with some linking words (although, because, so that), common phrasal verbs.",
    "upper": "CEFR B2: varied sentence length, relative clauses, a few less common words and natural collocations.",
    "advanced": "CEFR C1: sophisticated, idiomatic prose with complex sentences, precise vocabulary and subtle rhythm.",
}
FOCUS = {
    "poem": "Rhythm, line-end pauses and stressed syllables",
    "story": "Storytelling voice: pace, pauses and emphasis",
    "dialogue": "Two voices: natural intonation in questions and replies",
    "article": "Clear, steady delivery of information",
    "speech": "Persuasive stress and confident phrasing",
    "letter": "A warm, personal tone",
}


def detect_kind(request: str) -> str:
    text = request.lower()
    for kind, keys in KINDS.items():
        if any(k in text for k in keys):
            return kind
    return "article"


def word_range(kind: str, level: str) -> tuple[int, int]:
    lo, hi = WORDS_FOR_LEVEL[level]
    return (int(lo * 0.6), int(hi * 0.8)) if kind == "poem" else (lo, hi)


class Written(BaseModel):
    title: str = Field(max_length=80)
    text: str = Field(max_length=2500)


def clean(text: str) -> str:
    text = re.sub(r"[*_#>`]+", "", text).replace("\r", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return "\n".join(line.strip() for line in text.split("\n") if line.strip())


def acceptable(text: str, kind: str, level: str) -> bool:
    lo, hi = word_range(kind, level)
    n = len(text.split())
    if not (lo * 0.8 <= n <= hi * 1.25):
        return False
    return not re.search(r"\d|[^\w\s.,;:!?'’‘\"“”()\-–—]", text)


def _prompt(request: str, kind: str, level: str, words: list[str]) -> str:
    lo, hi = word_range(kind, level)
    use = f"Naturally include as many of these words as fit: {', '.join(words)}." if words else ""
    shape = {
        "poem": "Write it as a poem with one line per line break; end every line with punctuation so the reader knows where to pause.",
        "dialogue": "Write it as a dialogue: one speaker's turn per line, no speaker names or labels.",
    }.get(kind, "Write it as continuous prose in one or two paragraphs.")
    return f"""You write reading-aloud practice for learners of English.
Write an original {kind} for this request: "{request}".
Level: {LEVEL_GUIDE[level]}
Length: {lo} to {hi} words.
{shape}
{llm.BRITISH_STYLE}
Write numbers as words. No digits, no lists, no markdown, no emojis, no names of real living people.
{use}
If the request is unsuitable for a learning app, write instead about a calm everyday topic.
Return JSON with "title" (at most six words) and "text"."""


def generate(request: str, level: str, words: list[str]) -> dict:
    """Return {kind, level, title, focus, text, source}."""
    kind = detect_kind(request)
    for _ in range(2):
        out = llm.generate(_prompt(request, kind, level, words), Written)
        if out:
            text = clean(out.text)
            if acceptable(text, kind, level):
                return {"kind": kind, "level": level, "title": clean(out.title)[:80] or kind.title(), "focus": FOCUS[kind], "text": text, "source": "gemini"}
    return {**closest(request, kind, level), "source": "library"}


def closest(request: str, kind: str, level: str) -> dict:
    """The library piece of the requested kind nearest the requested level, preferring topic overlap."""
    order = LEVELS[level]["order"]
    req = set(re.findall(r"[a-z]+", request.lower()))

    def rank(piece: dict) -> tuple:
        topic = len(req & set(re.findall(r"[a-z]+", (piece["title"] + " " + piece["text"]).lower())))
        return (piece["kind"] != kind, abs(LEVELS[piece["level"]]["order"] - order), -topic)

    piece = min(LIBRARY, key=rank)
    return {**piece, "focus": FOCUS[piece["kind"]]}


# Original pieces for when no Gemini key is configured. British English, numbers as words.
LIBRARY = [
    {"kind": "poem", "level": "beginner", "title": "Rain on the window", "text": (
        "Rain is tapping on the glass,\nsoft and slow, it will not pass.\nI sit inside with tea and bread,\n"
        "a woolly jumper, warm and red.\nThe garden drinks, the flowers grow,\nthe puddles shine in rows below.\n"
        "Tomorrow, when the clouds have gone,\nthe sun will smile on everyone.")},
    {"kind": "poem", "level": "intermediate", "title": "The last bus home", "text": (
        "The last bus home is nearly empty now,\nits windows full of streetlight, gold and grey.\n"
        "A nurse is dozing, still in her blue coat;\na student hums the songs she heard today.\n"
        "We pass the bakery, the shuttered shops,\nthe park where summer tennis courts lie bare.\n"
        "Nobody speaks, and yet we are not strangers:\nwe share the quiet and the evening air.")},
    {"kind": "poem", "level": "upper", "title": "To my younger self", "text": (
        "You will not need to have the answers yet.\nMost of the doors you fear will open wide,\n"
        "and those that stay shut were never meant for you.\nBe kinder to your parents than you think\n"
        "you have the time or patience to be now.\nLearn one thing slowly, rather than ten fast,\n"
        "and keep the friends who laugh at the same jokes.\nThe worries that keep you awake at night\n"
        "will mostly seem, one morning, rather small.\nAnd when you fail, as everybody does,\n"
        "remember that the failing is the lesson,\nnot the verdict on the person you will be.")},
    {"kind": "poem", "level": "advanced", "title": "Tidewater", "text": (
        "The estuary keeps no record of the hours;\nit simply fills, and empties, and returns,\n"
        "indifferent to the harbour and its towers,\nthe anxious arithmetic of our concerns.\n"
        "Along the mudflats, oystercatchers bicker,\ntheir scarlet beaks recording what the tide\n"
        "has left behind: a bottle, rusted wicker,\na shoe that someone, somewhere, laid aside.\n"
        "We come here to be told we are not central,\nthat something older measures out the day,\n"
        "and find the lesson, though it is elemental,\nis one we must keep learning anyway.")},
    {"kind": "story", "level": "beginner", "title": "The lost umbrella", "text": (
        "Anna left her umbrella on the train. It was blue with small white spots, and it was a present from her grandmother. "
        "She felt terrible. The next morning, she went back to the station and asked at the ticket office. A kind man smiled "
        "and opened a cupboard. Inside, there were hats, gloves, books and twenty umbrellas. At the very back, she saw blue "
        "and white spots. Anna laughed with relief and thanked him twice.")},
    {"kind": "story", "level": "upper", "title": "The interview", "text": (
        "Priya had rehearsed her answers so many times that she could have recited them in her sleep. Yet as soon as she sat "
        "down opposite the three interviewers, her carefully prepared sentences seemed to dissolve. The first question was not "
        "about her experience at all. Instead, the chairwoman asked her to describe a time she had changed her mind. Priya "
        "hesitated, then told them honestly about a university debate in which an opponent had persuaded her that she was "
        "wrong. She explained how uncomfortable it had felt, and how much she had learnt from it. When she finished, the room "
        "was quiet. Then the chairwoman put down her pen and said, rather unexpectedly, that it was the most useful answer "
        "she had heard all week.")},
    {"kind": "dialogue", "level": "intermediate", "title": "Booking a table", "text": (
        "Good evening, the Riverside Restaurant. How can I help?\n"
        "Hello. I'd like to book a table for four on Saturday evening, please.\n"
        "Of course. What time would suit you?\nAround half past seven, if possible.\n"
        "I'm afraid we're fully booked at half past seven, but we have a table at eight o'clock.\n"
        "Eight o'clock is fine. Could we possibly sit by the window?\n"
        "I'll make a note of that. May I take your name?\nIt's Daniel Hughes.\n"
        "Lovely. That's a table for four at eight on Saturday, Mr Hughes. We look forward to seeing you.")},
    {"kind": "article", "level": "advanced", "title": "The return of the night train", "text": (
        "Across Europe, the overnight sleeper train is enjoying an unlikely revival. For decades, cheap flights seemed to have "
        "made it obsolete: why spend twelve hours rattling through the darkness when you could cross the continent in two? Yet "
        "a combination of environmental concern and weariness with airport queues has persuaded a growing number of travellers "
        "to reconsider. Operators have responded by investing in modern carriages with private cabins, decent bedding and, "
        "crucially, reliable timetables. Critics point out that tickets often cost more than the equivalent flight, and that "
        "the network remains patchy. Nevertheless, for passengers who regard the journey as part of the holiday rather than an "
        "inconvenience to be endured, the appeal is obvious: you fall asleep in one country and wake up in another.")},
    {"kind": "speech", "level": "upper", "title": "A toast to the team", "text": (
        "I'd like to say a few words before we eat. When this project began, none of us knew whether it would work. We had a "
        "tight budget, an even tighter deadline and, frankly, more questions than answers. What made the difference was not "
        "any single brilliant idea. It was the way everyone kept turning up, offering help without being asked and admitting "
        "mistakes early, before they became disasters. That kind of trust is rare, and it is worth far more than any award. "
        "So please raise your glasses: to patience, to good humour, and to the people around this table.")},
    {"kind": "letter", "level": "intermediate", "title": "A note to a new neighbour", "text": (
        "Dear Sam, welcome to the street! We live at the blue house on the corner, and we wanted to say hello properly. "
        "The bins are collected on Tuesday mornings, and the little shop by the bus stop sells the best bread in town. "
        "If you ever need anything, from a ladder to a cup of sugar, please knock on our door. We are usually at home in "
        "the evenings. We hope you will be very happy here. Best wishes, Helen and Mark.")},
]
