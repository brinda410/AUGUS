# AUGUS

**An AI coach that takes you from first words to IELTS Speaking band 7.5+.** A six-stage learning path scores your proficiency from 0 to 100 using your own practice. You answer out loud. AUGUS transcribes exactly what you said, including pauses, fillers and repetitions, and scores pronunciation with a model trained on expert ratings. It measures intonation from the audio signal, checks relevance and coherence with sentence embeddings, and estimates a band range per IELTS criterion. It then turns your weak points into a daily plan and spaced-repetition review. A LangGraph examiner agent runs full mock tests and asks follow-up questions when an answer is thin.

> Band scores are estimates from measured features, shown as ranges. They are not official IELTS results; see [Limitations](#limitations).

<!-- EVAL-SUMMARY:START -->
| What is measured | Result | How |
|---|---|---|
| Reading-aloud error detection | **0 false alarms**, **100% precision**, **97.8% recall** (88/90 planted mistakes) | all 12 passages read exactly and with planted mistakes, full audio pipeline |
| Speech recognition | **0.5% WER**, 100% of fillers and repetitions kept | faster-whisper small.en + verbatim prompt (1.4% WER without it) |
| Pronunciation scorer vs. expert ratings | Pearson **r = 0.56** vs 0.14 for the rule baseline | LightGBM on all 2,500 speechocean762 training utterances, tested on 125 unseen speakers |
| Answer relevance | ROC AUC **0.987** | bge-small embeddings, 120 question/answer pairs |
| Grammatical-range detector | F1 **0.98** | 30 hand-labelled sentences |
| Hallucination guard (evidence filter) | **18/18** quotes classified correctly | invented, paraphrased and silently corrected quotes |
| Examiner agent compliance | **100%** of 500 simulated tests | part order, timing, probing rules |
| Learner model (BKT) | AUC **0.76** vs 0.70 last-observation baseline | 200 simulated learners |
<!-- EVAL-SUMMARY:END -->

Full numbers, method and known errors: [evals/REPORT.md](evals/REPORT.md).

## What it does

| Area | Feature |
|---|---|
| **Learning path (0→100)** | Six stages from Foundations (A1–A2) to Exam ready (C1–C2, band 7.5+), each with goals measured from your own data (readings, words, answers, mock tests, reviews, skill mastery); one proficiency score with partial credit for every goal |
| **Reading aloud** | Ask for anything to read ("a poem about the monsoon", "a job interview conversation") and AUGUS writes it in British English at your level, optionally using your daily words; plus 12 graded passages from beginner (A2) to advanced (C1), each training a sound or reading skill. Your recording is aligned word by word to the text: every word marked correct, unclear, misread (with what was heard) or skipped; scores for accuracy, pace (words correct per minute), phrasing, clarity and expression; specific tips; click any word to hear yourself |
| **Daily words** | Five new words every day that never run out: a curated bank first, then words written for your level by Gemini (validated) or filled in from the dictionary. Your word level adapts: it rises as you learn and holds while words take many tries. A word counts as learnt once you use it correctly in your own sentence; learnt-word count, streak, 7-day chart; learnt words become review cards |
| **Dictionary (British)** | Any English word with its British pronunciation: Received Pronunciation IPA, a UK recording where one exists (proxied, so the page loads no third-party media), a British synthetic voice at normal and slow speed, meanings and examples; add any word to your daily list |
| **British English throughout** | Content is in British spelling and vocabulary, voices default to en-GB, and the scorer maps British and American spellings to one form so either is accepted |
| **Recording storage** | See how much audio you store; delete audio only (scores kept) or everything, by age, by type, or select answers in History |
| **MCP server for AI assistants** | The same engine as seven MCP tools (score a reading, analyse an answer, British pronunciation, write a passage, and more), so Claude Desktop, Cursor or VS Code can run a practice session; plus an agent skill that tells the assistant how |
| **Speaking practice** | IELTS Part 1 interview questions, Part 2 cue cards with a 1-minute preparation timer and notes, Part 3 discussion questions; 70 original questions across 18 topics |
| **Mock test agent** | LangGraph state machine plays the examiner: plans a full test (two Part 1 topics, one cue card, linked Part 3), reads introductions aloud, enforces timing, and **probes short Part 3 answers** with a follow-up ("Why do you think that is?"), generated from your own words when Gemini is configured |
| **Verbatim transcription** | Whisper with word timestamps and a disfluent priming prompt, so "um", "uh" and repeated words are kept for fluency scoring |
| **Fluency** | Speech rate, mean length of run, long pauses, fillers per minute, repetitions, start delay |
| **Pronunciation model** | Gradient-boosted model trained on 5,000 expert-scored utterances (speechocean762) predicts an accuracy score from recogniser confidence, timing and prosody features; per-word clarity heatmap |
| **Intonation** | Pitch contour, pitch variation in semitones, pitch range and monotone detection with Praat (Parselmouth) |
| **Coherence** | Relevance to the question (embedding similarity, threshold tuned by eval), Part 2 cue-card coverage per bullet, linking devices by function (contrast, cause, example, sequence…) |
| **Lexical resource** | Lexical diversity (MTLD), share of less common words |
| **Grammatical range** | Detects conditionals, relative clauses, passives, present perfect and subordinate clauses offline, and says which ones you haven't tried |
| **Language feedback** (optional) | Grammar corrections with rule and error type, better word choices, and a rewrite of your answer one band higher (Gemini, JSON schema) |
| **Hallucination guard** | Every piece of feedback that quotes you is kept only if those exact words are in your transcript |
| **Band estimates** | Half-band range and confidence per criterion, overall band and CEFR level, with the evidence each estimate used |
| **Say it again** | Re-record a corrected sentence; AUGUS checks that the fix is now in your speech |
| **Learner model** | Bayesian knowledge tracing over 17 sub-skills (fillers, pace, linking, articles, intonation…) updated after every answer |
| **Daily coach** | Today's plan: warm-up questions on topics you haven't covered, a long turn, two drills for your weakest skills, and due reviews |
| **Spaced repetition** | Your own mistakes, misread words, new vocabulary and unclear words become review cards scheduled with FSRS |
| **Progress** | Band trends, CEFR level, skill mastery bars, topic coverage, speaking speed and fillers over time, streak |
| **Accounts and privacy** | Sign-up, demo sandbox, data export (JSON), delete account, audio auto-deleted after 90 days |

## Architecture

```mermaid
flowchart LR
    B[Browser<br/>React + MediaRecorder] -->|HTTPS| API[FastAPI<br/>auth, CSRF, rate limits]
    API --> P[Analysis pipeline]
    API --> AG[Examiner agent<br/>LangGraph]
    API --> L[Learner model<br/>BKT + FSRS]
    API --> DB[(SQLModel<br/>SQLite / PostgreSQL)]
    P --> W[faster-whisper<br/>CTranslate2 int8]
    W --> PAR{{parallel stages}}
    PAR --> PR[Prosody<br/>Praat]
    PAR --> CO[Coherence<br/>bge-small ONNX]
    PAR --> M[Fluency, lexical,<br/>grammar range]
    PR --> PS[Pronunciation<br/>gradient-boosted trees]
    M --> PS
    PS --> FB[Gemini feedback<br/>+ evidence filter]
    CO --> FB
    FB --> BE[Band estimator v1]
```

After transcription, the prosody and embedding stages run in parallel threads (Praat, ONNX Runtime and NumPy release the GIL). Every stage is timed, and the timings are exported as Prometheus histograms.

## Tech stack

| Layer | Technology |
|---|---|
| Speech recognition | faster-whisper (CTranslate2, int8 on CPU), PyAV decoding to 16 kHz |
| ML models | LightGBM pronunciation regressor (trained here), BAAI/bge-small-en-v1.5 embeddings via fastembed (ONNX Runtime), Praat via Parselmouth |
| Agent | LangGraph `StateGraph` with persisted state; optional Gemini for generated probes and feedback (Pydantic JSON schema) |
| Learner modelling | Bayesian knowledge tracing (own implementation), FSRS v6 scheduler |
| Backend | FastAPI, SQLModel (SQLite locally, PostgreSQL ready), Pydantic Settings |
| Frontend | React 19, TypeScript, Vite, Bootstrap 5, Recharts, Web Audio + MediaRecorder |
| ML tooling | LightGBM, pandas, PyArrow, scikit-learn, SciPy, Hugging Face `datasets`, jiwer (training and evals only; the server runs the trained trees with a 90-line pure-Python evaluator, tested to match LightGBM to 1e-9) |
| Quality | pytest (96 tests, 88% coverage, gate 75%), ruff, offline eval gate in CI, CodeQL, pip-audit, npm audit, Dependabot |
| Observability | Prometheus metrics (`/metrics`), request IDs, JSON logs |
| Delivery | Multi-stage Docker image (non-root, read-only root filesystem), GitHub Actions, Render Blueprint (`render.yaml`), Postgres via `DATABASE_URL` |

## Security

| Control | Implementation |
|---|---|
| Passwords | Argon2id; at least 10 characters, common and trivial passwords rejected |
| Sessions | Random 256-bit token in an `HttpOnly`, `SameSite=Lax`, `Secure` cookie; only its SHA-256 is stored; 14-day expiry; sign out everywhere on password change |
| CSRF | Double-submit token (`augus_csrf` cookie + `X-CSRF-Token` header) on every state-changing request |
| Brute force | Per-IP sliding-window rate limits (login, sign-up, analysis, agent) and account lockout after 5 failed logins for 15 minutes |
| Authorisation | Every query is scoped to the signed-in user; admin-only routes; first account becomes admin |
| Audit log | Sign-ins, failures, lockouts, password changes, exports and deletions recorded with IP |
| Input | Upload size and type checks, decoded with PyAV, Pydantic validation on every body |
| Headers | Strict CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy` (microphone self only), HSTS in production |
| Origin protection | Optional `ORIGIN_VERIFY_SECRET`: when set, requests without that `X-Origin-Verify` header (added by a CDN in front) are rejected |
| Container | Non-root user; with Docker Compose, a read-only root filesystem, dropped capabilities and `no-new-privileges` |
| Supply chain | CodeQL, pip-audit, npm audit, Dependabot; `/metrics` behind a bearer token in production |
| Privacy | Data export, account deletion, audio retention limit, demo accounts deleted after 24 hours |

## Run it locally

Requirements: Python 3.11+, Node.js 20+, about 2 GB of disk for models and packages.

```powershell
# Backend (the virtual environment lives outside the repo to keep the project folder small)
python -m venv $HOME\.venvs\augus
& $HOME\.venvs\augus\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt
copy backend\.env.example backend\.env      # optionally add GEMINI_API_KEY
cd backend; uvicorn app.main:app --reload --port 8000
```

```powershell
# Frontend (second terminal)
cd frontend; npm install; npm run dev
```

Open <http://localhost:5173>, create an account (or click **Try the demo**) and allow the microphone. The first answer downloads the Whisper model (about 250 MB).

Or run everything in one container: `docker compose up --build`, then open <http://localhost:8000>.

### Tests and evals

```powershell
cd backend; pytest -q --cov=app            # 96 tests
cd ..; ruff check backend evals ml scripts
python evals/run_offline.py --check        # grammar range, evidence filter, examiner, BKT, bands (CI gate)
python evals/run_models.py all             # relevance, ASR and end-to-end reading (needs the models)
python evals/make_report.py                # writes evals/REPORT.md
```

### Train the pronunciation model

```powershell
python ml/pronunciation/extract_features.py --split test  --stride 4
python ml/pronunciation/extract_features.py --split train --stride 4
python ml/pronunciation/train.py           # writes backend/models/ and evals/results/pronunciation.json
python scripts/build_demo_data.py          # demo account history, produced by the real pipeline
```

Feature extraction streams the speechocean762 parquet files from Hugging Face (CC BY 4.0) into `~/.cache/augus`. Several clips are packed into each 30-second Whisper window, which makes extraction about 6× faster than one clip per window.

## Use AUGUS from an AI assistant (MCP)

`backend/app/mcp_server.py` serves AUGUS's engine over the [Model Context Protocol](https://modelcontextprotocol.io), so an assistant can score a recording the learner made, explain British pronunciation or run a mock question. It runs locally over stdio, with the same models as the web app and no account.

| Tool | What it does |
|---|---|
| `score_reading(audio_path, passage_id or text)` | Word-by-word read-aloud scoring: misread words with what was heard, skipped and unclear words, five sub-scores, tips |
| `analyze_answer(audio_path, question, part)` | Verbatim transcript, estimated bands, fluency and pronunciation measurements, language feedback |
| `list_passages(level)` / `write_passage(request, level)` | Graded passages, or a new one on any topic in British English |
| `practice_question(part, topic)` | An IELTS Speaking question, with cue-card points for Part 2 |
| `uk_pronunciation(word)` | British IPA, meanings and examples |
| `check_word_usage(word, sentence)` | Checks a learner's own sentence with a new word |

Add it to your assistant's MCP configuration (Claude Desktop: `claude_desktop_config.json`; Cursor: `.cursor/mcp.json`), with your own paths:

```json
{
  "mcpServers": {
    "augus": {
      "command": "C:/Users/<you>/.venvs/augus/Scripts/python.exe",
      "args": ["-m", "app.mcp_server"],
      "env": { "PYTHONPATH": "C:/path/to/AUGUS/backend" }
    }
  }
}
```

Only audio files (at most 25 MB) are read; any other path is refused with a message the assistant can show, while details of unexpected failures stay on the server. `skills/augus-speaking-coach/SKILL.md` is an agent skill that tells the assistant how to run a session with these tools. Tested through a real MCP client (`tests/test_mcp_server.py`); over stdio, a 21-second reading is scored in about 10 seconds on a laptop CPU.

## Deploy to Render (free)

`render.yaml` is a Render Blueprint: one Docker web service on the free plan, rebuilt on every push to `main`.

1. Create a free Postgres database at [Neon](https://neon.tech) and copy its connection string. (Render's free web services have no persistent disk; without a database URL, accounts are lost whenever the service restarts.)
2. In the [Render dashboard](https://dashboard.render.com): **New → Blueprint**, connect this repository, and fill in `DATABASE_URL` (the Neon string) and, optionally, `GEMINI_API_KEY`.
3. The first build takes about 10 minutes. The app is then at `https://augus-….onrender.com`.

Sized for the free plan's 512 MB of memory: Whisper `tiny.en`, the embedding model off (so the answer-relevance and cue-card coverage checks are skipped), recordings kept 7 days. Measured peak memory while analysing answers: about 440 MB. Free services sleep after 15 minutes without traffic, so the first request after that takes about a minute. On a paid plan, set `WHISPER_MODEL=small.en` and `EMBEDDINGS_ENABLED=true` for the accuracy reported in the evals.

## Configuration

Settings come from environment variables or `backend/.env` (see `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | empty | Turns on grammar, vocabulary and rewrite feedback, and generated examiner probes |
| `WHISPER_MODEL` | `small.en` | `tiny.en` fits a 512 MB server (used on Render's free plan); `medium.en` is more accurate |
| `DATABASE_URL` | SQLite in `backend/data/` | Any SQLAlchemy URL; `postgres://` URLs from Neon or Render work as given |
| `ENVIRONMENT` | `development` | `production` turns on secure cookies, HSTS, JSON logs and model warm-up |
| `ALLOW_REGISTRATION` / `DEMO_ENABLED` | `true` | Close sign-ups or the demo sandbox |
| `AUDIO_RETENTION_DAYS` | `90` | Recordings older than this are deleted |
| `ORIGIN_VERIFY_SECRET` | empty | Required `X-Origin-Verify` header, when a CDN sits in front |
| `METRICS_TOKEN` | empty | Bearer token for `/metrics` in production |

## Project layout

```
backend/app/
  main.py               API: auth, practice, mock test, coach, review, progress, admin, metrics
  security.py           Argon2, sessions, CSRF, rate limits, lockout, audit
  pipeline.py           analysis pipeline with parallel stages and timings
  speech/               PyAV decoding, faster-whisper wrapper
  analysis/             fluency, lexical, prosody, pronunciation (with a LightGBM-free tree evaluator), coherence, grammar range, feedback, bands
  agents/examiner.py    LangGraph examiner
  learner/              knowledge tracing, FSRS review, daily coach, learning path
  reading/              graded passages, passages written on request, read-aloud scoring (alignment, WCPM, phrasing)
  llm.py                structured Gemini calls with offline fallbacks
  mcp_server.py         MCP server: the engine as tools for AI assistants
  vocab/                daily-words bank, sentence checking, dictionary
  routers/              reading, words and recordings-storage APIs
backend/tests/          API, security, learning and analysis tests
frontend/src/           pages (Landing, My path, Coach, Speaking, Reading aloud, Daily words, Mock test, Report, Review, Progress…), components, API client
ml/pronunciation/       feature extraction and training on speechocean762
evals/                  eval data, runners, results and REPORT.md
render.yaml             Render deployment
skills/                 agent skill for running a practice session through the MCP server
.github/workflows/      CI, CodeQL
```

## Limitations

- **Band estimates are not calibrated** against examiner-scored IELTS recordings, which are not openly available. They are transparent rules over measured features, shown as ranges with a confidence level.
- The pronunciation model predicts utterance-level accuracy from recogniser and prosody features; it does not do phoneme-level alignment (goodness of pronunciation), and speechocean762 is read speech from Mandarin L1 speakers.
- The ASR and reading evals use synthetic US voices (no British voice was installed on the eval machine), which are cleaner than real learners.
- Retraining on 4x more data moved the pronunciation model only from r = 0.557 to 0.563: the limit is the features (recogniser confidence and prosody), not the data. Phoneme-level acoustic features would be the next step.
- Reading-aloud scoring works at word level. Minimal-pair mispronunciations (*class* for *glass*) can be autocorrected by Whisper's language model; catching them needs phoneme-level recognition.
- AUGUS covers speaking, reading aloud and vocabulary; the IELTS listening, reading and writing papers are not covered.
- Without a Gemini key, grammar accuracy is not checked; the grammar band then rests on range only and is marked low-confidence.

## License and data

Code: MIT. speechocean762 is CC BY 4.0 (Zhang et al., 2021). The questions, reading passages and word bank were written for AUGUS.

IELTS is a registered trademark of the British Council, IDP: IELTS Australia and Cambridge University Press & Assessment. AUGUS is an independent project and is not affiliated with or endorsed by them.
