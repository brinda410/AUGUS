# AUGUS — Project Status

A feature is listed as done only when it is implemented **and** verified. Numbers come from `evals/REPORT.md`.

Last updated: 2026-12-17 · Milestones 1–6 built on branch `feature/full-coach`

## Done
| Area | Item | Verified by |
|---|---|---|
| Speech | Browser recording, upload validation (size, magic bytes) | API tests; Chrome |
| Speech | PyAV decoding + faster-whisper with verbatim prompt | Real recording end to end (word-perfect on a 23 s sample); ASR eval |
| Analysis | Fluency, lexical diversity, less common words | Unit tests |
| Analysis | Prosody (pitch variation, range, monotone) with Praat | Real recording through the running server |
| Analysis | Pronunciation scorer (LightGBM on speechocean762) | Trained and evaluated on unseen speakers (`evals/results/pronunciation.json`) |
| Analysis | Relevance, cue-card coverage, linking devices (bge-small) | Relevance eval, AUC 0.987; threshold tuned from it |
| Analysis | Grammatical range detector | Eval F1 0.97; two detector bugs found by the eval and fixed |
| Analysis | Gemini feedback with evidence filter | Evidence eval 18/18; live API not run (no key configured) |
| Analysis | Band estimator v1 (ranges, confidence, CEFR) | Unit tests; monotonicity eval |
| Agent | LangGraph examiner with probing | 500 simulated tests, 100% structural compliance |
| Learner | BKT over 17 skills, FSRS review cards, daily coach | Unit tests; BKT eval AUC 0.76 vs 0.70 baseline |
| Accounts | Sign-up, sign-in, demo sandbox, export, delete account, admin stats | API and security tests (14) |
| Security | Argon2id, hashed session tokens, CSRF, rate limits, lockout, audit log, CSP and headers, origin secret | Security tests |
| Ops | Prometheus metrics, request IDs, JSON logs, retention cleanup | Tests; `/metrics` |
| App | Landing, auth, Home, Coach, Practice, Mock test, Report (pronunciation heatmap, pitch chart, coherence, grammar range), Review, Progress, History, Settings | Built and checked in the browser: sign-up, real answer report, Coach, Progress, Review |
| Delivery | Dockerfile, compose, CloudFormation (EC2 + CloudFront), CI, CodeQL, deploy workflow, Dependabot | Template and workflows written; **not yet deployed** (needs your AWS sign-in) |

## Tests
- Backend: 52 passing (`pytest -q`), ruff clean.
- Offline eval gate: `python evals/run_offline.py --check` passes.
- Frontend: TypeScript build passes; lint has only React-compiler style warnings.

## Not done
| Item | Why |
|---|---|
| AWS deployment | Needs the AWS CLI installed and signed in to your account |
| Public GitHub repo | Needs your go-ahead to publish |
| Calibrated band scores | Needs examiner-scored IELTS recordings, which are not openly available |
| Fine-tuned grammar model (QLoRA) | Dropped to keep the stack CPU-only and the disk small; Gemini + evidence filter instead |

## Known limitations
- Band estimates are rule-based ranges, not official scores.
- The ASR eval uses synthetic voices; real learner speech will have higher WER.
- Cloud instance uses Whisper `base.en` to stay within CloudFront's 60 s timeout.
