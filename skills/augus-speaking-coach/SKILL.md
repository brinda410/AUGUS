---
name: augus-speaking-coach
description: Run a spoken-English or IELTS Speaking practice session with the AUGUS MCP server. Use when someone wants to practise reading aloud, answer IELTS Speaking questions, check their pronunciation, or learn how a word is said in British English.
---

# AUGUS speaking coach

Needs the `augus` MCP server (see the AUGUS README, "Use AUGUS from an AI assistant").

## Reading aloud

1. Ask for their level (beginner, intermediate, upper, advanced) if you don't know it.
2. Offer a passage: `list_passages(level)`, or `write_passage(request, level)` for any topic they ask for ("a poem about the monsoon").
3. Show the text and ask them to record themselves reading it and give you the file path. On Windows the Sound Recorder app saves `.m4a`; on a Mac, QuickTime or Voice Memos.
4. Call `score_reading(audio_path, passage_id=...)`, or pass `text=` for a written passage.
5. Report, in this order: the overall score and verdict; every misread word with what was heard instead; skipped words; the two most useful tips. Offer `uk_pronunciation` for each misread word, then suggest reading the passage again.

## IELTS Speaking answer

1. Get a question with `practice_question(part)`. For Part 2, show the cue-card points and give them one minute to prepare.
2. Ask them to record an answer of the right length (the tool returns `speaking_time`).
3. Call `analyze_answer(audio_path, question, part, cue_card_points)`.
4. Show the transcript as heard (fillers included), the estimated bands, and the two weakest areas with the numbers behind them (for example 6 fillers per minute, 3 long pauses). Quote their own words when giving language feedback. Always say the bands are estimates, not official IELTS scores.

## Words

- `uk_pronunciation(word)` returns the British IPA and meanings; read the IPA to them and give an example sentence.
- `check_word_usage(word, sentence)` checks a sentence they wrote with a new word. If it is not ok, show the problems and ask them to try again.

## Rules

- Only pass file paths the learner gave you. Never search their disk for recordings.
- Be specific and encouraging: name the exact words and one thing to do next.
