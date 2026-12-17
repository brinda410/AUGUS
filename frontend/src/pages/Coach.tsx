import { useEffect, useState } from 'react'
import { Button, ProgressBar } from 'react-bootstrap'
import { Link } from 'react-router-dom'
import { ErrorState, Loading, PageTitle } from '../components/ui'
import { api } from '../lib/api'
import { CRITERIA } from '../lib/format'
import { speak, ttsSupported } from '../lib/tts'
import type { CoachPlan, Drill, SkillRow } from '../lib/types'

export function SkillBars({ skills }: { skills: SkillRow[] }) {
  const observed = skills.filter((s) => s.mastery !== null)
  if (!observed.length) return <div className="text-2 small">Answer a few questions and your skill profile appears here.</div>
  return (
    <div className="d-flex flex-column gap-3">
      {CRITERIA.map((c) => {
        const rows = observed.filter((s) => s.criterion === c.key)
        if (!rows.length) return null
        return (
          <div key={c.key} className={`c-${c.key}`}>
            <div className="small fw-semibold mb-2" style={{ color: 'var(--c-text)' }}>
              <i className={`bi ${c.icon} me-1`} aria-hidden="true" />{c.short}
            </div>
            {rows.map((s) => (
              <div key={s.skill} className="skill-row" title={s.description}>
                <span className="small">{s.label}</span>
                <div className="skill-track" role="img" aria-label={`${s.label}: ${Math.round((s.mastery ?? 0) * 100)}% mastery`}>
                  <div className="skill-fill" style={{ width: `${Math.round((s.mastery ?? 0) * 100)}%` }} />
                </div>
                <span className="small tabular text-2" style={{ width: 40, textAlign: 'right' }}>
                  {s.mastered ? <i className="bi bi-check-circle-fill text-success" aria-label="mastered" /> : `${Math.round((s.mastery ?? 0) * 100)}%`}
                </span>
              </div>
            ))}
          </div>
        )
      })}
    </div>
  )
}

function DrillCard({ drill }: { drill: Drill }) {
  return (
    <div className="panel h-100">
      <div className="d-flex justify-content-between align-items-start mb-2 gap-2">
        <div>
          <div className="small text-2">{drill.label}</div>
          <div className="fw-semibold">{drill.title}</div>
        </div>
        <span className="chip tabular">{Math.round(drill.mastery * 100)}%</span>
      </div>
      <ProgressBar now={drill.mastery * 100} className="mb-3" style={{ height: 4 }} />
      <ol className="ps-3 mb-3 small">
        {drill.steps.map((s) => <li key={s} className="mb-1">{s}</li>)}
      </ol>
      {drill.words && (
        <div className="d-flex flex-wrap gap-2 mb-3">
          {drill.words.map((w) => (
            <button key={w} className="chip chip-btn" onClick={() => speak(w)} disabled={!ttsSupported}>
              <i className="bi bi-volume-up" aria-hidden="true" /> {w}
            </button>
          ))}
        </div>
      )}
      {drill.text && (
        <div className="soft-card small mb-3">
          {drill.text}
          {ttsSupported && (
            <Button size="sm" variant="link" className="text-decoration-none ps-2" onClick={() => speak(drill.text!)}>
              <i className="bi bi-volume-up me-1" aria-hidden="true" />Listen
            </Button>
          )}
        </div>
      )}
      {drill.question && (
        <Link className="btn btn-dark btn-sm" to={`/practice/${drill.question.part}?q=${drill.question.id}`}>
          <i className="bi bi-mic me-1" aria-hidden="true" />Practise: {drill.question.text}
        </Link>
      )}
      {drill.kind === 'part2' && <Link className="btn btn-dark btn-sm" to="/practice/2">Open a cue card</Link>}
      {drill.kind === 'review' && <Link className="btn btn-dark btn-sm" to="/review">Open review cards</Link>}
    </div>
  )
}

export default function Coach() {
  const [plan, setPlan] = useState<CoachPlan | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = () => {
    setError(null)
    api.coachPlan().then(setPlan).catch((e) => setError(e.message))
  }
  useEffect(load, [])

  if (error) return <div className="page"><ErrorState message={error} onRetry={load} /></div>
  if (!plan) return <div className="page"><Loading label="Planning today’s session" /></div>

  const total = plan.steps.reduce((s, x) => s + x.minutes, 0)
  return (
    <div className="page">
      <PageTitle
        title="Today’s plan"
        subtitle={<>About {total} minutes · today’s focus: <strong>{plan.focus.join(' and ')}</strong></>}
      />
      <div className="row g-4">
        <div className="col-lg-8 d-flex flex-column gap-3">
          {plan.steps.map((step, i) => (
            <section key={step.key} className="panel">
              <div className="panel-title">
                <span className="step-n">{i + 1}</span> {step.title}
                <span className="ms-auto small text-2 fw-normal">{step.minutes} min</span>
              </div>
              {step.key === 'warmup' && (
                <div className="d-flex flex-column gap-2">
                  {step.questions.map((q) => (
                    <Link key={q.id} to={`/practice/1?q=${q.id}`} className="list-row text-decoration-none text-reset">
                      <i className="bi bi-chat-dots text-2" aria-hidden="true" /><span className="flex-grow-1">{q.text}</span>
                      <i className="bi bi-chevron-right text-3" aria-hidden="true" />
                    </Link>
                  ))}
                </div>
              )}
              {step.key === 'long_turn' && (
                <Link to={`/practice/2?q=${step.question.id}`} className="list-row text-decoration-none text-reset">
                  <i className="bi bi-card-text text-2" aria-hidden="true" /><span className="flex-grow-1">{step.question.text}</span>
                  <i className="bi bi-chevron-right text-3" aria-hidden="true" />
                </Link>
              )}
              {step.key === 'drills' && (
                <div className="row g-3">
                  {step.drills.map((d) => <div key={d.skill} className="col-md-6"><DrillCard drill={d} /></div>)}
                </div>
              )}
              {step.key === 'review' && (
                <div className="d-flex align-items-center justify-content-between flex-wrap gap-2">
                  <span className="text-2">{step.due_cards ? `${step.due_cards} card(s) due from your own mistakes.` : 'No cards due. New cards appear after each answer.'}</span>
                  <Link to="/review" className={`btn btn-sm ${step.due_cards ? 'btn-dark' : 'btn-outline-dark'}`}>Review</Link>
                </div>
              )}
            </section>
          ))}
        </div>
        <div className="col-lg-4">
          <section className="panel">
            <div className="panel-title"><i className="bi bi-bar-chart-steps" aria-hidden="true" /> Skill mastery</div>
            <p className="small text-2">Probability you have mastered each sub-skill, updated after every answer (Bayesian knowledge tracing).</p>
            <SkillBars skills={plan.skills} />
          </section>
        </div>
      </div>
    </div>
  )
}
