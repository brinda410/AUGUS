"""Graded read-aloud passages, written for AUGUS.

Four levels, from beginner (CEFR A2) to advanced (C1). Each passage has a focus: the sound,
rhythm or reading skill it trains. Numbers are written as words. Spelling and vocabulary are British; the scorer maps British and
American spellings to one form, so it does not matter which spelling the recogniser writes.
"""

from dataclasses import asdict, dataclass

LEVELS = {
    "beginner": {"label": "Beginner", "cefr": "A2", "target_wpm": 95, "order": 1},
    "intermediate": {"label": "Intermediate", "cefr": "B1", "target_wpm": 110, "order": 2},
    "upper": {"label": "Upper-intermediate", "cefr": "B2", "target_wpm": 125, "order": 3},
    "advanced": {"label": "Advanced", "cefr": "C1", "target_wpm": 140, "order": 4},
}


@dataclass(frozen=True)
class Passage:
    id: str
    level: str
    title: str
    focus: str
    text: str


PASSAGES: dict[str, Passage] = {p.id: p for p in [
    # ------------------------------------------------------------ beginner (A2)
    Passage("b-morning", "beginner", "My morning", "Short sentences and the -s ending",
            "I wake up at seven every day. First, I drink a glass of water. Then I take a shower and get dressed. "
            "My sister makes tea for the family. We eat bread and eggs together. After breakfast, I walk to the bus stop. "
            "The bus comes at eight."),
    Passage("b-market", "beginner", "At the market", "Clear vowels in short words",
            "On Sunday we go to the market. It is big and busy. There are red apples, green beans and yellow bananas. "
            "My mother likes fresh fish, so we buy some for lunch. The man at the fruit stall is very friendly. "
            "He always gives me a small orange."),
    Passage("b-friend", "beginner", "My best friend", "Linking words: and, but, because",
            "My best friend is called Ravi. He is tall and he has short black hair. We met at school ten years ago. "
            "He likes football, but I like cricket. We often play games on the weekend because we both love sports. "
            "He is funny and kind."),
    # ------------------------------------------------------------ intermediate (B1)
    Passage("i-city", "intermediate", "A changing city", "Past tense -ed endings",
            "When my grandparents moved to the city, it looked very different. The streets were quiet and most people travelled by bicycle. "
            "Over the years, the population increased quickly. Companies opened new offices, and builders replaced the old houses with tall blocks of flats. "
            "Today the city is crowded and noisy, but it offers many more opportunities than it did in the past."),
    Passage("i-phone", "intermediate", "Phones and sleep", "Sentence stress on key words",
            "Many students use their phones late at night. They check messages, watch videos and scroll through social media. "
            "However, the bright light from the screen tells the brain that it is still daytime. As a result, it becomes harder to fall asleep. "
            "Doctors suggest putting the phone away at least an hour before bed and reading a paper book instead."),
    Passage("i-trip", "intermediate", "A trip to the hills", "Pausing at commas and full stops",
            "Last summer, my family decided to spend a week in the hills. The journey took almost nine hours, and the road was narrow and winding. "
            "When we finally arrived, the air was cool and fresh. Every morning, we walked through tea gardens and watched the clouds move across the valley. "
            "It was the most relaxing holiday I have ever had."),
    # ------------------------------------------------------------ upper-intermediate (B2)
    Passage("u-remote", "upper", "Working from home", "Contrast and intonation on however, although",
            "Working from home has become common for millions of employees. Supporters argue that it saves time and money, since nobody has to commute. "
            "Although many workers feel more productive, others find it difficult to separate their professional and personal lives. "
            "Managers, meanwhile, worry that teams lose the informal conversations that often lead to new ideas. "
            "As a result, a growing number of companies are choosing a hybrid model."),
    Passage("u-plastic", "upper", "The problem with plastic", "Th sounds and consonant clusters",
            "Plastic is cheap, light and extremely durable, which is exactly why it has become a serious environmental threat. "
            "Most of the plastic ever produced still exists in some form, often as tiny particles that are invisible to the naked eye. "
            "These particles have been found in rivers, in the deepest parts of the ocean, and even in the food we eat. "
            "Reducing single-use packaging is therefore one of the most effective steps that individuals can take."),
    Passage("u-language", "upper", "Learning a language as an adult", "Word stress in longer words",
            "It is often said that children learn languages more easily than adults. Research suggests, however, that adults have certain advantages. "
            "They can understand grammatical explanations, use effective study strategies and connect new vocabulary to what they already know. "
            "What adults usually lack is time and the willingness to make mistakes in public. "
            "Regular conversation practice, even for fifteen minutes a day, can make a remarkable difference."),
    # ------------------------------------------------------------ advanced (C1)
    Passage("a-attention", "advanced", "The attention economy", "Rhythm in long, complex sentences",
            "In an economy where information is abundant, attention has become the scarce resource. "
            "Digital platforms compete relentlessly for it, refining their designs to maximise the time that users spend scrolling. "
            "Critics contend that this business model rewards outrage and sensationalism, while undermining our capacity for sustained concentration. "
            "Defenders counter that people remain free to choose what they consume. "
            "The truth, inevitably, lies somewhere in between, but the debate raises profound questions about autonomy and responsibility."),
    Passage("a-cities", "advanced", "Designing livable cities", "Academic vocabulary and weak forms",
            "Urban planners increasingly recognise that the quality of public space shapes the health and happiness of entire communities. "
            "Wide pavements, shaded parks and reliable public transport encourage residents to walk, to linger and to interact with one another. "
            "Conversely, cities designed primarily around private cars tend to fragment neighbourhoods and isolate vulnerable groups. "
            "Reversing such patterns requires not only investment, but also a willingness to challenge assumptions that have dominated planning for decades."),
    Passage("a-memory", "advanced", "How memory works", "Intonation in lists and qualifying clauses",
            "Contrary to popular belief, memory does not function like a video recording. "
            "Each time we recall an event, the brain reconstructs it, filling gaps with expectations, emotions and information acquired later. "
            "This is why eyewitness testimony, however confident, can be surprisingly unreliable. "
            "Psychologists have demonstrated that even subtle changes in the wording of a question can alter what people believe they saw. "
            "Understanding this process has significant implications for education, law and everyday relationships."),
]}


def as_dict(p: Passage) -> dict:
    level = LEVELS[p.level]
    return {**asdict(p), "level_label": level["label"], "cefr": level["cefr"], "target_wpm": level["target_wpm"], "word_count": len(p.text.split())}


def ordered() -> list[Passage]:
    return sorted(PASSAGES.values(), key=lambda p: LEVELS[p.level]["order"])
