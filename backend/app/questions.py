"""Question bank in the style of IELTS Speaking. All questions are original to this project."""

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Question:
    id: str
    part: int
    topic: str
    text: str
    bullets: tuple[str, ...] = field(default_factory=tuple)  # Part 2 cue-card prompts
    follow_up_of: str | None = None  # Part 3: the Part 2 card it extends


PART1 = {
    "Work or study": [
        "Do you work or are you a student?",
        "What do you enjoy most about your studies?",
        "Is there anything you would like to change about your course?",
    ],
    "Hometown": [
        "Where is your hometown?",
        "What do people usually do for fun in your hometown?",
        "Has your hometown changed much since you were a child?",
    ],
    "Daily routine": [
        "What is the busiest part of your day?",
        "Do you prefer mornings or evenings? Why?",
        "Would you like to change anything about your daily routine?",
    ],
    "Technology": [
        "Which app do you use most often?",
        "How has your phone changed the way you study?",
        "Do you think you spend too much time online?",
    ],
    "Food": [
        "What kind of food do you like to eat?",
        "Do you enjoy cooking? Why or why not?",
        "Is there a dish from your region that visitors should try?",
    ],
    "Weather": [
        "What is the weather like where you live?",
        "Does the weather affect your mood?",
        "Which season do you look forward to most?",
    ],
    "Music": [
        "What kind of music do you listen to?",
        "Did you learn to play an instrument as a child?",
        "Do you prefer listening to music alone or with friends?",
    ],
    "Reading": [
        "Do you read more now than you did a few years ago?",
        "What was the last thing you read for pleasure?",
        "Do you prefer paper books or reading on a screen?",
    ],
    "Travel": [
        "Do you like travelling? Why?",
        "What is the most interesting place you have visited?",
        "How do you usually plan a trip?",
    ],
    "Sport and exercise": [
        "Do you play any sport?",
        "How do people in your country usually stay fit?",
        "Did you enjoy sport at school?",
    ],
}

PART2 = [
    ("p2-skill", "Learning", "Describe a skill you learned that took a long time to master.",
     ("what the skill was", "when and how you started learning it", "what made it difficult"),
     "and explain how you felt when you finally mastered it."),
    ("p2-place", "Places", "Describe a quiet place you like to go to.",
     ("where it is", "how you found it", "what you do there"),
     "and explain why you like spending time there."),
    ("p2-person", "People", "Describe a person who has had a strong influence on your studies.",
     ("who this person is", "how you know them", "what they did"),
     "and explain why their influence mattered to you."),
    ("p2-tech", "Technology", "Describe a piece of technology you could not live without.",
     ("what it is", "when you started using it", "how often you use it"),
     "and explain why it is so important to you."),
    ("p2-event", "Events", "Describe a celebration you enjoyed.",
     ("what was celebrated", "where and when it happened", "who was there"),
     "and explain why you enjoyed it."),
    ("p2-decision", "Decisions", "Describe an important decision you made.",
     ("what the decision was", "when you made it", "what options you considered"),
     "and explain how you feel about it now."),
    ("p2-book", "Media", "Describe a book, film or series that changed the way you think.",
     ("what it was", "when you read or watched it", "what it was about"),
     "and explain how it changed your thinking."),
    ("p2-goal", "Ambitions", "Describe a goal you hope to achieve in the next five years.",
     ("what the goal is", "why you chose it", "what you are doing to reach it"),
     "and explain how achieving it would change your life."),
    ("p2-problem", "Problem solving", "Describe a time you solved a difficult problem.",
     ("what the problem was", "when it happened", "how you solved it"),
     "and explain what you learned from the experience."),
    ("p2-journey", "Travel", "Describe a journey that did not go as planned.",
     ("where you were going", "what went wrong", "what you did about it"),
     "and explain how you felt about the journey afterwards."),
]

PART3 = {
    "p2-skill": [
        "Why do some people give up learning new skills quickly?",
        "Are practical skills valued as much as academic knowledge in your country?",
        "How might the skills people need change in the next twenty years?",
    ],
    "p2-place": [
        "Why do people in cities find it hard to find quiet places?",
        "Should governments create more public green spaces?",
        "Is it important for young people to spend time alone?",
    ],
    "p2-person": [
        "What makes someone a good teacher?",
        "Do role models matter more for children or for adults?",
        "Can online learning replace the influence of a teacher in the classroom?",
    ],
    "p2-tech": [
        "Has technology made people more or less productive?",
        "Should children be limited in how much technology they use?",
        "Who should be responsible for protecting people's data online?",
    ],
    "p2-event": [
        "Why are traditional celebrations still important?",
        "Have celebrations become too commercial?",
        "How do celebrations differ between generations?",
    ],
    "p2-decision": [
        "Do young people today have more choices than their parents did?",
        "Should parents make important decisions for their teenage children?",
        "Why do some people find it difficult to make decisions?",
    ],
    "p2-book": [
        "Do films and series influence young people more than books?",
        "Should schools teach media literacy?",
        "Why do some stories remain popular for centuries?",
    ],
    "p2-goal": [
        "Is it better to set long-term or short-term goals?",
        "Does society put too much pressure on young people to succeed?",
        "How do personal goals change as people get older?",
    ],
    "p2-problem": [
        "Is problem solving something that can be taught?",
        "Do people work better alone or in teams when solving problems?",
        "What problems will the next generation have to solve?",
    ],
    "p2-journey": [
        "How has travel changed in your country over the last few decades?",
        "Is travelling abroad necessary to understand other cultures?",
        "What can be done to make public transport more reliable?",
    ],
}


def _build() -> dict[str, Question]:
    bank: dict[str, Question] = {}
    for t_index, (topic, questions) in enumerate(PART1.items()):
        for q_index, text in enumerate(questions):
            qid = f"p1-{t_index}-{q_index}"
            bank[qid] = Question(id=qid, part=1, topic=topic, text=text)
    for qid, topic, text, bullets, explain in PART2:
        bank[qid] = Question(id=qid, part=2, topic=topic, text=text, bullets=(*bullets, explain))
    for card_id, questions in PART3.items():
        topic = bank[card_id].topic
        for index, text in enumerate(questions):
            qid = f"p3-{card_id[3:]}-{index}"
            bank[qid] = Question(id=qid, part=3, topic=topic, text=text, follow_up_of=card_id)
    return bank


QUESTIONS = _build()


def as_dict(question: Question) -> dict:
    data = asdict(question)
    data["bullets"] = list(question.bullets)
    return data
