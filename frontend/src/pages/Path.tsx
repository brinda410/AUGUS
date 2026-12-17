import { useEffect, useState } from 'react'
import { ProgressBar } from 'react-bootstrap'
import { Link } from 'react-router-dom'
import { ErrorState, Loading, PageTitle } from '../components/ui'
import { api } from '../lib/api'
import type { LearningPath, PathGoal } from '../lib/types'

export function ScoreRing({ score, size = 132 }: { score: number; size?: number }) {
  const tone = score >= 70 ? 'good' : score >= 30 ? 'ok' : 'low'
  return (
    <div className={`score-ring ${tone}`} style={{ ['--pct' as string]: `${score}%`, width: size, height: size }}>
      <span className="tabular">{score}</span>
      <small>/ 100</small>
    </div>
  )
}

export function GoalRow({ goal }: { goal: PathGoal }) {
  return (
    <Link to={goal.link} className={`goal-row ${goal.done ? 'done' : ''}`}>
      <i className={`bi ${goal.done ? 'bi-check-circle-fill' : 'bi-circle'}`} aria-hidden="true" />
      <span className="flex-grow-1">{goal.label}</span>
      <span className="small text-3 tabular">{goal.display}</span>
      {!goal.done && <ProgressBar now={goal.progress * 100} style={{ width: 70, height: 5 }} />}
    </Link>
  )
}

/** Compact card for the Home page. */
export function PathSummary() {
  const [path, setPath] = useState<LearningPath | null>(null)
  useEffect(() => {
    api.learningPath().then(setPath).catch(() => setPath(null))
  }, [])
  if (!path) return null
  const stage = path.stages.find((s) => s.key === path.current_stage)!
  return (
    <section className="path-summary mb-4">
      <ScoreRing score={path.score} size={96} />
      <div className="flex-grow-1 min-w-0">
        <div className="small text-3">English proficiency · stage {path.stages.indexOf(stage) + 1} of {path.stages.length}</div>
        <div className="h5 mb-2">{stage.title} <span className="small text-3 fw-normal">{stage.cefr} · {stage.ielts}</span></div>
        {path.next.slice(0, 2).map((g) => <GoalRow key={g.key} goal={g} />)}
      </div>
      <Link to="/path" className="btn btn-outline-dark rounded-pill align-self-start flex-shrink-0">My path</Link>
    </section>
  )
}

export default function Path() {
  const [path, setPath] = useState<LearningPath | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = () => {
    setError(null)
    api.learningPath().then(setPath).catch((e) => setError(e.message))
  }
  useEffect(load, [])
  if (error) return <ErrorState message={error} onRetry={load} />
  if (!path) return <Loading />
  return (
    <div className="page">
      <PageTitle
        title="My path to exam-ready"
        subtitle="Six stages from first words to IELTS Speaking band 7.5+. Every goal is measured from your own practice, so your score moves each time you speak, read or learn a word."
      />
      <div className="path-hero mb-4">
        <ScoreRing score={path.score} />
        <div>
          <div className="h5 mb-1">Proficiency score {path.score} / 100</div>
          <div className="text-2 mb-2">Your next steps:</div>
          {path.next.map((g) => <GoalRow key={g.key} goal={g} />)}
        </div>
      </div>
      <ol className="path-stages">
        {path.stages.map((s, i) => {
          const state = s.done ? 'done' : s.key === path.current_stage ? 'current' : 'locked'
          return (
            <li key={s.key} className={`path-stage ${state}`}>
              <div className="stage-dot" aria-hidden="true">{s.done ? <i className="bi bi-check-lg" /> : i + 1}</div>
              <div className="stage-body">
                <div className="d-flex flex-wrap align-items-baseline gap-2">
                  <h2 className="h5 mb-0">{s.title}</h2>
                  <span className="chip">{s.cefr}</span>
                  <span className="chip">{s.ielts}</span>
                  <span className="ms-auto small text-3 tabular">{s.from}–{s.to}</span>
                </div>
                <p className="small text-2 mb-2">{s.summary}</p>
                <ProgressBar now={s.progress * 100} style={{ height: 6 }} className="mb-2" />
                {state !== 'locked' || s.progress > 0 ? s.goals.map((g) => <GoalRow key={g.key} goal={g} />) : (
                  <div className="small text-3">{s.goals.length} goals unlock as you progress.</div>
                )}
              </div>
            </li>
          )
        })}
      </ol>
      <p className="small text-3 mt-3">
        Stage levels follow the CEFR scale and the IELTS Speaking bands usually associated with it. AUGUS measures speaking, reading aloud and vocabulary;
        the IELTS listening, reading and writing papers are not covered.
      </p>
    </div>
  )
}
