import { Link, Navigate } from 'react-router-dom'
import { Brand } from '../components/ui'
import { useAuth } from '../lib/auth'
import { DemoButton } from './Auth'

const FEATURES = [
  { icon: 'bi-mic', title: 'Verbatim transcription', body: 'Whisper with word timings keeps every “um”, pause and restart, which IELTS fluency scores depend on.', c: 'fluency' },
  { icon: 'bi-soundwave', title: 'Pronunciation model', body: 'A LightGBM scorer trained on 5,000 expert-scored recordings (speechocean762), plus pitch and stress analysis.', c: 'pronunciation' },
  { icon: 'bi-diagram-3', title: 'Grammar range and accuracy', body: 'Complex-structure detection offline, and optional LLM corrections that are dropped if they quote words you never said.', c: 'grammar' },
  { icon: 'bi-book', title: 'Vocabulary and coherence', body: 'Lexical diversity (MTLD), less common words, linking devices by type, and answer relevance from sentence embeddings.', c: 'lexical' },
  { icon: 'bi-person-video3', title: 'AI examiner', body: 'A LangGraph agent runs Parts 1–3, links Part 3 to your cue card and probes short answers like a real examiner.', c: 'fluency' },
  { icon: 'bi-bullseye', title: 'Coach and spaced review', body: 'Bayesian knowledge tracing per sub-skill picks today’s drills; your own mistakes become FSRS review cards.', c: 'lexical' },
]

const STEPS = [
  ['Speak', 'Answer an IELTS-style question out loud.'],
  ['Measure', 'Speech, pronunciation, grammar, vocabulary and coherence are measured from your recording.'],
  ['Understand', 'Band ranges per criterion, each with the evidence behind it.'],
  ['Improve', 'Targeted drills and review cards built from your own answers.'],
]

export default function Landing() {
  const { user, ready } = useAuth()
  if (ready && user) return <Navigate to="/" replace />
  return (
    <div className="landing">
      <header className="landing-nav">
        <Brand />
        <nav className="d-flex align-items-center gap-2">
          <a className="btn btn-link text-decoration-none text-2 d-none d-sm-inline-block" href="https://github.com/brinda410/augus" target="_blank" rel="noreferrer noopener" id="repo-link">
            <i className="bi bi-github me-1" aria-hidden="true" />Code
          </a>
          <Link to="/login" className="btn btn-link text-decoration-none">Sign in</Link>
          <Link to="/register" className="btn btn-dark">Get started</Link>
        </nav>
      </header>

      <section className="landing-hero">
        <span className="chip mb-3"><i className="bi bi-stars" aria-hidden="true" /> Speech AI · IELTS Speaking</span>
        <h1 className="font-display fw-normal">
          <span className="gradient-text">Speak. Get measured.</span>
          <br />
          Improve where it counts.
        </h1>
        <p className="lead text-2 mx-auto">
          AUGUS listens to your spoken English, measures fluency, pronunciation, grammar and vocabulary from the recording itself,
          and turns your mistakes into practice.
        </p>
        <div className="d-flex flex-wrap gap-2 justify-content-center">
          <Link to="/register" className="btn btn-dark btn-lg">Create a free account</Link>
          <DemoButton size="lg" />
        </div>
        <p className="small text-3 mt-3 mb-0">The demo opens a private sandbox with sample answers. Nothing to install.</p>
      </section>

      <section className="landing-band">
        <div className="landing-grid">
          {FEATURES.map((f) => (
            <div key={f.title} className={`feature-card c-${f.c}`}>
              <span className="feature-icon"><i className={`bi ${f.icon}`} aria-hidden="true" /></span>
              <h2 className="h6 fw-semibold mt-3 mb-1">{f.title}</h2>
              <p className="small text-2 mb-0">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="landing-steps">
        {STEPS.map(([title, body], i) => (
          <div key={title} className="step">
            <span className="step-n">{i + 1}</span>
            <div>
              <div className="fw-semibold">{title}</div>
              <div className="small text-2">{body}</div>
            </div>
          </div>
        ))}
      </section>

      <section className="landing-honest soft-card">
        <i className="bi bi-shield-check fs-4" aria-hidden="true" />
        <div>
          <div className="fw-semibold mb-1">Honest scores, private recordings</div>
          <div className="small text-2">
            Scores are estimated band ranges with the evidence behind them, never official IELTS results. Model accuracy is measured
            and published in the project’s evaluation report. Recordings are private to your account, deleted automatically after a
            retention period, and never used for training unless you opt in.
          </div>
        </div>
      </section>

      <footer className="landing-footer small text-3">© {new Date().getFullYear()} AUGUS · Not affiliated with IELTS, the British Council, IDP or Cambridge.</footer>
    </div>
  )
}
