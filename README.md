# AUGUS

**Spoken-English and IELTS Speaking coach.** You answer out loud; AUGUS transcribes exactly what you said (including pauses and fillers), measures fluency, vocabulary and clarity, checks grammar against your own words, estimates a band range per IELTS criterion, and turns your mistakes into practice.

> Scores are estimates from measured features, not official IELTS results. See *How scoring works* below.

## Features

| Feature | What it does |
|---|---|
| Practice by part | Part 1 interview questions, Part 2 cue cards with a 1-minute preparation timer and notes, Part 3 discussion questions |
| Full mock test | Examiner voice reads each part's introduction and questions; Part 2 prep and the 2-minute limit run automatically; one combined report at the end |
| Interactive replay | Your recording with a word-by-word transcript: click any word to hear it; pauses, fillers, unclear words and grammar issues are marked in place |
| Fluency measurements | Speech rate, words between pauses, long pauses, fillers per minute, repetitions, start delay |
| Vocabulary measurements | Lexical diversity (MTLD), share of less common words (word-frequency based) |
| Clarity | Words the recogniser was unsure about (a pronunciation proxy until the fine-tuned pronunciation model ships) |
| Grammar, vocabulary, coherence | Corrections with error type and rule, better word choices, relevance and linking words (Gemini API) |
| Evidence check | Any correction that quotes words not found in your transcript is discarded automatically |
| Band-up rewrite | Your own answer rewritten one band higher, with each change tagged by criterion and explained |
| Say it again | Re-record the corrected sentence; AUGUS checks that the fix is now in your speech |
| Progress | Band trends per criterion, speaking speed and fillers over time, the grammar patterns you repeat, streak |
| Privacy | Everything stays on the machine running the server; one-click delete of all recordings and results |

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 19 + TypeScript (Vite), Bootstrap 5 with a custom theme, Bootstrap Icons, Recharts, Web Audio + MediaRecorder |
| Backend | FastAPI (Python), SQLModel (SQLite locally, PostgreSQL in production) |
| Speech recognition | faster-whisper (Whisper `small.en`, int8 on CPU) with word timestamps and a verbatim prompt that keeps fillers |
| Analysis | Pure-Python fluency and MTLD measures, `wordfreq` for word rarity |
| Language feedback | Gemini API with a JSON schema, then an evidence filter |
| Tests | pytest (analysis unit tests + API tests with a fake speech model) |

## Setup

### Requirements

- Python 3.11 or newer
- Node.js 20 or newer
- About 1 GB of free disk space (speech model + packages)
- A microphone and Chrome, Edge, Firefox or Safari
- Optional: a free Gemini API key from <https://aistudio.google.com/apikey> for grammar, vocabulary, coherence and rewrite feedback

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements-dev.txt
cp .env.example .env          # Windows: copy .env.example .env
```

Open `backend/.env` and paste your key after `GEMINI_API_KEY=` (or leave it empty to run without the language check).

```bash
uvicorn app.main:app --reload --port 8000
```

Check it: <http://localhost:8000/api/health>. API docs: <http://localhost:8000/api/docs>.

The first answer you submit downloads the Whisper `small.en` model (about 250 MB) from Hugging Face, so that first analysis takes longer. Later answers start immediately.

### 2. Frontend (second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>, allow microphone access, and set your name under **Settings**.

### 3. Run the tests

```bash
cd backend
pytest -q
cd ../frontend
npm run build      # type-checks and builds
```

## Configuration

All settings live in `backend/.env` (see `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | empty | Turns on grammar, vocabulary, coherence and rewrite feedback |
| `GEMINI_MODEL` | `gemini-3.6-flash` | Any current Gemini model id |
| `WHISPER_MODEL` | `small.en` | `base.en` is faster; `medium.en` is more accurate but slower |
| `WHISPER_DEVICE` | `cpu` | `cuda` if you have an NVIDIA GPU |
| `WHISPER_COMPUTE_TYPE` | `int8` | `float16` on GPU |
| `DATABASE_URL` | SQLite in `backend/data/` | Any SQLAlchemy URL, e.g. PostgreSQL |
| `MAX_UPLOAD_MB` | `15` | Largest accepted recording |

## How scoring works

1. **Measurements** come straight from your recording: word timings give speech rate, pauses and runs; the transcript gives lexical diversity and less common words; recogniser confidence gives clarity.
2. **Language check** (optional) returns grammar errors and word-choice issues, each quoting your words. Quotes that aren't in the transcript are dropped.
3. **Band estimates** (version `v0-rules-uncalibrated`) map those features to a half-band range per criterion with transparent rules in `backend/app/analysis/bands.py`. They are not yet calibrated against official scores.

Planned: a pronunciation model fine-tuned on speechocean762, a QLoRA-tuned grammar model, and trained band estimators with published agreement figures. See `docs/ARCHITECTURE_PLAN.md`.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Can't reach the AUGUS server" | Start the backend on port 8000 (step 1) |
| "Could not analyse the recording" on the first try | The speech model is downloading or failed to download. Check the backend terminal and your internet connection, then try again |
| Microphone blocked | Click the lock icon in the address bar, allow the microphone, reload |
| No examiner voice | Your browser has no English text-to-speech voice; questions still show as text. Choose a voice in Settings |
| Grammar card says "Needs the language check" | Add `GEMINI_API_KEY` to `backend/.env` and restart the backend |

## Project layout

```
backend/
  app/
    main.py            API routes, upload checks, security headers
    pipeline.py        analysis pipeline for one answer
    speech/            faster-whisper wrapper
    analysis/          fluency, lexical, clarity, feedback, bands, say-it-again
    questions.py       original IELTS-style question bank
  tests/               pytest suite
frontend/
  src/pages/           Home, Practice, Mock test, Report, Session report, Progress, History, Settings, 404
  src/components/      Layout, speaking panel, report widgets, shared UI
  src/lib/             API client, recorder hook, text-to-speech, preferences
docs/ARCHITECTURE_PLAN.md
PROJECT_STATUS.md
```
