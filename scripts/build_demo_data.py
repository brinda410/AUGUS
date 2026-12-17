"""Build backend/app/demo_data.json: demo answers produced by the real pipeline.

Scripts are read by the Windows speech voices, from slow and hesitant (early answers)
to faster and more fluent (later ones), so a demo account shows a believable learning
curve. Every number in the file comes from running the analysis on that audio; nothing
is typed in by hand. Run after training the pronunciation model:

    python scripts/build_demo_data.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.pipeline import analyse
from app.questions import QUESTIONS

CACHE = Path(os.environ.get("AUGUS_CACHE", Path.home() / ".cache" / "augus")) / "demo"
OUT = ROOT / "backend" / "app" / "demo_data.json"

# (question id, voice, speaking rate -10..10, script)
ANSWERS = [
    ("p1-1-0", "David", -4, "Um, my hometown is, uh, a small town. It is in south of India. Um, it is, it is near the sea. People are, uh, friendly."),
    ("p1-4-0", "Zira", -3, "I like, um, spicy food. Uh, my favourite is dosa. I eat it, uh, every morning with, um, chutney. It is very tasty food."),
    ("p1-3-0", "David", -3, "Um, I use WhatsApp most. I use it for, uh, talking to my family and friends. Also, um, we share notes for college on it."),
    ("p2-place", "Zira", -2, "I want to talk about, um, a small library near my house. I found it two years ago when I was walking home. Uh, I go there on weekends to read and study. I like it because it is very quiet, and, um, nobody disturbs me. There are big windows and old wooden tables, so it feels calm. I think, uh, it is the best place in my area to concentrate."),
    ("p3-place-1", "David", -1, "Yes, I think they should. Parks give people a place to exercise and relax, and, um, they also reduce pollution. In my city there are very few green spaces, so children play on the road, which is dangerous."),
    ("p1-2-0", "Zira", -1, "The busiest part of my day is definitely the morning. I have to get ready, catch the bus at seven and reach college by eight, so it's always a bit of a rush, although I've got used to it."),
    ("p2-skill", "David", 0, "I'd like to talk about learning to swim, which took me almost a year. I started when I was twelve at a local pool, and at first I was terrified of deep water. My coach was very patient, though, and she made me practise breathing before anything else. Whenever I wanted to give up, she reminded me how far I had come. If I hadn't had such a good teacher, I would have stopped after a month. When I finally swam a whole length on my own, I felt incredibly proud, and that experience taught me that slow progress is still progress."),
    ("p3-skill-0", "Zira", 0, "I think many people expect quick results, and when they don't improve fast, they lose motivation. Adults are also busy with work and family, so practising regularly is hard. On the other hand, people who set small goals usually stick with it, because they can see their progress every week."),
]


def synthesise(i: int, voice: str, rate: int, text: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"demo_{i:02d}.wav"
    if not path.exists():
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.SelectVoice('Microsoft {voice} Desktop'); $s.Rate = {rate};"
            f"$s.SetOutputToWaveFile('{path}');"
            "$s.Speak([Console]::In.ReadToEnd()); $s.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", script], input=text, text=True, check=True)
    return path


def main() -> None:
    out = []
    for i, (qid, voice, rate, text) in enumerate(ANSWERS):
        question = QUESTIONS[qid]
        result = analyse(synthesise(i, voice, rate, text), question)
        result["metrics"].pop("timings", None)
        out.append({"part": question.part, "question_id": qid, "question_text": question.text, **result})
        overall = (result["bands"].get("overall") or {}).get("mid")
        print(f"{qid:12s} words={result['metrics']['word_count']:3d} overall={overall}")
    OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
