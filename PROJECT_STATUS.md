# AUGUS — Project Status

Updated after every development phase. A feature is listed as done only when it is implemented **and** tested.

Last updated: 2026-12-17 · Milestone 1 (record → analyse → report) built

## Done
| Area | Item | Verified by |
|---|---|---|
| Speech | Browser recording (MediaRecorder) with live input level, time limits, minimum length | Chrome with simulated microphone: record, too-short warning, upload |
| Speech | Upload validation (size limit, audio signature check) | API tests; real Chrome WebM upload accepted |
| Speech | faster-whisper transcription with word timestamps and verbatim prompt | Code review only: the model could not be downloaded in the build environment (see Known issues) |
| Analysis | Fluency: speech rate, articulation rate, pauses, long pauses, mean length of run, fillers, repetitions, start delay | Unit tests |
| Analysis | Vocabulary: MTLD lexical diversity, less common words | Unit tests |
| Analysis | Clarity proxy from recognition confidence | Unit tests |
| Analysis | Gemini feedback with JSON schema and evidence filter | Evidence filter unit-tested; schema builds offline; live API call not run (no key in build environment) |
| Analysis | Band ranges v0 (rule-based, uncalibrated) | Unit tests (monotonicity, half bands, minimum length) |
| Analysis | Say it again: word diff and fix check | Unit + API tests |
| App | Home, practice by part, mock test, report, mock-test report, progress, history, settings, 404 | Rendered in Chrome at 1440 px and 390 px; no console errors; no horizontal overflow |
| App | Delete one answer / delete all data | API tests |

## Not started / next
| Milestone | Item |
|---|---|
| M2 | Pronunciation model fine-tuned on speechocean762, with correlation report |
| M3 | QLoRA grammar model (replace or compare with Gemini), ERRANT evaluation |
| M4 | LangGraph examiner and coach agents, LangSmith traces and evals |
| M5 | Trained and calibrated band estimators; mistake clustering; spaced repetition |
| M6 | Accounts and authentication, AWS deployment, CI/CD, security audit |

## Tests
- Backend: 16 passing (`pytest -q`).
- Frontend: TypeScript build passes (`npm run build`).

## Benchmarks
None run yet. No latency or accuracy figures may be quoted until measured.

## Known issues and limitations
- End-to-end analysis with the real Whisper model has not been run in the build environment because Hugging Face downloads were blocked there; it needs a first run on a normal internet connection.
- Band estimates are uncalibrated rules; they show direction, not official scores.
- Clarity is a proxy from recognition confidence, not a phoneme-level pronunciation score.
- Single-user local app: there are no accounts yet, so it should not be exposed on a public network until M6.
- Analysis runs inside the request; very long recordings on slow CPUs may take a minute or more.
