# AUGUS — Architecture and Implementation Plan

> Status: **original plan, kept for reference.** Most of it is now built; the README describes the system as it is, and `PROJECT_STATUS.md` lists what is done and what changed from this plan (for example, the QLoRA grammar model was replaced by Gemini plus an evidence filter to keep the stack CPU-only).

## 1. Product

AUGUS is a spoken-English coach. Its first and main mode is IELTS Speaking preparation; around it sits a general path from beginner (CEFR A2) to advanced (C2).

The user speaks; AUGUS listens, transcribes exactly what was said (including hesitations), measures fluency, pronunciation, grammar and vocabulary, estimates a band range for each IELTS criterion, explains the evidence behind every score, and builds the next practice session around the user's actual weaknesses.

### The daily loop (what the first user actually does)
| Step | Time | What happens |
|---|---|---|
| Warm-up | 3 min | Two Part 1 questions, adapted to weak topics |
| Long turn | 4 min | One Part 2 cue card: 1 min preparation with a notes pad, up to 2 min speaking |
| Feedback | 5 min | Scores per criterion with evidence, transcript with marked errors, pronunciation heatmap, "upgrade this answer" rewrite at the next band |
| Drills | 5 min | Targeted exercises generated from today's errors: minimal pairs, shadowing, re-say the corrected sentence, paraphrase drills |
| Review | 3 min | Spaced-repetition cards for vocabulary and corrections due today |

Weekly: one full mock test (Parts 1–3, examiner voice, timed) and a progress report.

## 2. IELTS Speaking structure the simulator follows
- Three parts, 11–14 minutes in total: Part 1 introduction and interview (4–5 min), Part 2 individual long turn with a cue card, Part 3 two-way discussion on more abstract ideas linked to Part 2.
- Four equally weighted criteria: Fluency and Coherence, Lexical Resource, Grammatical Range and Accuracy, Pronunciation. Bands 0–9.
- Source: ielts.org and British Council test-format pages. AUGUS shows **estimated** band ranges, never official scores.

## 3. Analysis pipeline (per spoken answer)

```
Browser mic (MediaRecorder, 16 kHz mono)
   │ streamed chunks over WebSocket
   ▼
Voice activity detection (Silero VAD) ──▶ pauses, speaking time
   ▼
Speech recognition (faster-whisper, int8, word timestamps)
   ├─▶ Filled-pause detector (fine-tuned audio classifier: "um", "uh", "er")
   ▼
Verbatim transcript with timings + disfluency marks
   ├─▶ Fluency features     speech rate, articulation rate, pause count/length,
   │                        mean length of run, filler rate, repetitions, self-corrections
   ├─▶ Pronunciation        phoneme recognition (wav2vec2 phoneme CTC) aligned to the
   │                        expected phonemes (grapheme-to-phoneme) → mispronounced sounds;
   │                        fine-tuned pronunciation scorer; pitch range and stress (Praat/Parselmouth)
   ├─▶ Grammar              fine-tuned grammar-correction model → corrections + error types (ERRANT)
   ├─▶ Vocabulary           lexical diversity (MTLD), CEFR level profile of words used,
   │                        less-common words and collocations, repetition
   └─▶ Coherence            discourse markers, answer relevance to the question (embedding
                            similarity), cue-card point coverage, development of ideas
   ▼
Band estimator (per criterion, ordinal regression on the features + rubric-based model judgement)
   ▼
Feedback composer (every claim linked to evidence in the transcript or audio)
   ▼
Learner model update (skill mastery, error clusters, spaced-repetition queue)
```

### Why each piece exists
- **Whisper normally cleans speech up** (drops "um", fixes false starts). That hides exactly what IELTS fluency marks depend on. The filled-pause detector and word-level timings restore it.
- **Evidence-linked feedback:** a correction is only shown if the quoted words exist in the transcript, enforced by an automatic check. No invented mistakes.
- **Band ranges, not single numbers**, with a confidence level, because public data with real IELTS speaking bands is scarce (see section 6).

## 4. Machine learning components and what each one proves

| Component | Technique | Data | Metric to report |
|---|---|---|---|
| Filled-pause detector | Fine-tuned audio classifier (wav2vec2 or AST backbone) | Public filler-annotated podcast/speech corpora (licence to be verified) + own labelled clips | Precision/recall/F1 per filler class |
| Pronunciation scorer | Fine-tuned wav2vec2/HuBERT with regression head | speechocean762: 5,000 utterances, 250 non-native speakers, scored by five experts, CC BY 4.0 | Pearson correlation with human scores vs a goodness-of-pronunciation baseline |
| Accent robustness | Evaluate (and, if needed, LoRA-adapt) Whisper on Indian-accented English | Public Indian-English and L2 speech sets (licences to be verified) | Word error rate before/after |
| Grammar correction | **QLoRA** fine-tune of a small instruction model (1.5B–3B) to return corrections, error type and a one-line explanation as JSON | Public learner-error corpora (research licences), converted to spoken style; explanations distilled from a larger model and spot-checked | ERRANT F0.5; JSON validity; base vs fine-tuned vs large API model |
| Band estimators | Gradient-boosted ordinal regression per criterion | Features above; calibration set (section 6) | Mean absolute error in bands; % within ±0.5 band |
| Weakness clustering | Embeddings of error instances → HDBSCAN | The user's own error history | Cluster stability; used to choose drills |
| Topic classifier | Embedding + linear classifier for IELTS topics | Question bank | Accuracy; drives topic coverage |
| Skill mastery | Bayesian knowledge tracing per sub-skill (e.g. past tense, articles, /v/–/w/, fillers) | Drill and answer outcomes | Prediction accuracy of next-attempt success |
| Spaced repetition | FSRS scheduling | Review history | Retention rate |

This covers PyTorch, Hugging Face Transformers, LoRA/QLoRA with PEFT, classification, regression, clustering, neural networks, evaluation and inference optimization.

## 5. Generative and agent components (LangGraph + LangSmith)
- **Examiner agent:** a LangGraph state machine for the three parts. Enforces timing, picks Part 1 topics, hands out the cue card, asks follow-ups based on what the user actually said, moves into Part 3 on the same theme. Voice through a local text-to-speech model (Piper).
- **Coach agent:** reads the learner model and error clusters, writes the week's plan, generates drills (minimal pairs, shadowing scripts, paraphrase tasks, collocation practice), and produces "upgrade this answer": the user's own ideas rewritten at the next band, with the changes highlighted and explained.
- **Retrieval:** pgvector index of curated topic vocabulary, collocations and band-descriptor explanations, so suggestions stay grounded.
- **LangSmith:** traces every agent run; evaluation datasets check feedback faithfulness (quoted errors exist), JSON validity, drill relevance to the detected weakness, and examiner timing compliance. Regressions block deploys in CI.

## 6. Scoring honesty (designed in, not added later)
- There is little public speech data labelled with real IELTS Speaking bands. AUGUS therefore:
  1. trains sub-scores on data that has human labels (pronunciation on speechocean762, grammar on learner-error corpora);
  2. maps features to bands with a model calibrated on a small labelled set: public examiner-commented sample answers (used for evaluation only, not redistributed) and the user's own answers scored by a qualified tutor or an official mock;
  3. reports band **ranges** with confidence and the evidence behind them;
  4. publishes agreement numbers (MAE, ±0.5 band rate) on the calibration set, and labels all scores "estimated, not official".

## 7. Learning paths
- **Placement:** a 6-minute speaking check estimates a CEFR level.
- **Levels A2 → C2:** guided conversation practice (role-play scenarios), pronunciation drills, grammar-in-speech drills, vocabulary sets by level.
- **IELTS mode** (B1 and above): daily loop, weekly mock, band trend per criterion, topic coverage map.

## 8. Tech stack
| Layer | Choice | Why |
|---|---|---|
| Web app | React + TypeScript (Vite), Bootstrap 5 with a custom theme, Bootstrap Icons, Recharts | Clean, familiar component system; fast builds |
| Audio capture | MediaRecorder + Web Audio API, streamed over WebSocket | Live transcript while speaking |
| API | FastAPI (Python), Pydantic | Same language as the ML code |
| Jobs | Redis + arq/Celery worker | Analysis runs off the request path |
| Database | PostgreSQL + pgvector | Users, attempts, features, scores, learner model, retrieval index |
| Storage | S3 (private, encrypted) | Audio recordings |
| Speech | faster-whisper (CTranslate2 int8), Silero VAD, wav2vec2 phoneme model, Parselmouth, g2p | CPU-friendly speech stack |
| NLP | spaCy, ERRANT, sentence-transformers | Error typing, lemmas, embeddings |
| ML | PyTorch, Transformers, PEFT, bitsandbytes, scikit-learn, LightGBM | Training and classic ML |
| LLM | Fine-tuned 1.5–3B model served with llama.cpp (GGUF, 4-bit) on CPU for grammar; hosted model API for examiner and coach dialogue | Fits the free AWS budget |
| Orchestration | LangGraph | Examiner and coach state machines |
| Observability | LangSmith, Prometheus | Traces, evals, latency |
| Experiments | Weights & Biases (free tier) | Training runs |
| Deploy | AWS EC2 `m7i-flex.large` (Docker Compose), RDS PostgreSQL, S3, CloudFront; GitHub Actions with AWS OIDC | Within free credits |

GPU-only work (QLoRA training, wav2vec2 fine-tuning) runs on free Colab/Kaggle GPUs; serving runs on CPU.

## 9. Inference performance targets (to be measured, not assumed)
- Time from end of speaking to full feedback for a 2-minute Part 2 answer: target under 20 s on the EC2 instance; measured p50/p95 reported.
- Optimisations: int8 Whisper, ONNX Runtime int8 for wav2vec2 models, pipeline stages run in parallel after transcription, streaming transcription during speech, cached examiner audio.

## 10. Privacy and security
- Voice recordings are personal data: explicit consent, encryption at rest, per-user isolation, retention setting, one-click "delete my recordings and data".
- No user audio is used for training unless the user opts in for that specific purpose.
- Auth: Argon2id, HttpOnly secure cookies, CSRF protection, rate limits on login and analysis endpoints, RBAC (learner, admin), security headers and CSP, secrets via environment with startup validation.

## 11. Design direction
- White backgrounds (`#FFFFFF` page, `#F7F8FA` panels), ink text `#0F172A`, one brand color, and **one fixed color per IELTS criterion** used consistently in every chart, badge and transcript highlight:
  - Fluency and Coherence — teal
  - Lexical Resource — violet
  - Grammatical Range and Accuracy — amber
  - Pronunciation — rose
- Final palette, fonts, logo and full-size screens to be produced and contrast-checked in the design phase.

## 12. Build order
| Milestone | Scope | Exit criteria |
|---|---|---|
| M1 | Record → transcribe → fluency features → basic feedback page | Works end to end on own recordings |
| M2 | Pronunciation scorer fine-tuned and evaluated on speechocean762 | Correlation reported vs baseline |
| M3 | Grammar QLoRA model + ERRANT evaluation; vocabulary and coherence features | Eval report; evidence-linked corrections |
| M4 | Examiner agent (full mock test) + coach agent + LangSmith evals | Full mock runs; eval suite in CI |
| M5 | Band estimators + calibration report; learner model, clustering, spaced repetition | Published agreement numbers |
| M6 | Dashboard, progress analytics, CEFR path, deploy to AWS, security audit, docs | Live URL; final audit |
