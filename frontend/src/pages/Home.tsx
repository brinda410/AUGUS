import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { band, CRITERIA, errorLabel, PART_LABEL } from '../lib/format'
import { usePrefs } from '../lib/settings'
import type { AttemptSummary, Progress, Question } from '../lib/types'
import { PathSummary } from './Path'

const SUGGESTIONS = [
  { to: '/practice/1', title: 'Warm up with quick interview questions', note: 'Part 1 · about 30 seconds each', icon: 'bi-chat-dots' },
  { to: '/practice/2', title: 'Speak for two minutes on a cue card', note: 'Part 2 · one minute to prepare', icon: 'bi-card-text' },
  { to: '/practice/3', title: 'Discuss a bigger idea in depth', note: 'Part 3 · give and support opinions', icon: 'bi-people' },
  { to: '/mock-test', title: 'Take a full mock speaking test', note: 'Parts 1–3 · about 12 minutes', icon: 'bi-stopwatch' },
  { to: '/reading', title: 'Read a passage aloud and get scored', note: 'Beginner to advanced · word by word', icon: 'bi-book' },
  { to: '/words', title: "Learn today's five words", note: 'Use each one in your own sentence', icon: 'bi-journal-text' },
]

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

export default function Home() {
  const [prefs] = usePrefs()
  const navigate = useNavigate()
  const [questions, setQuestions] = useState<Question[]>([])
  const [latest, setLatest] = useState<AttemptSummary | null>(null)
  const [progress, setProgress] = useState<Progress | null>(null)
  const [query, setQuery] = useState('')

  useEffect(() => {
    api.questions().then(setQuestions).catch(() => setQuestions([]))
    api.attempts(1).then((a) => setLatest(a[0] ?? null)).catch(() => setLatest(null))
    api.progress().then(setProgress).catch(() => setProgress(null))
  }, [])

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (q.length < 2) return []
    return questions.filter((x) => x.text.toLowerCase().includes(q) || x.topic.toLowerCase().includes(q)).slice(0, 6)
  }, [query, questions])

  const surprise = () => {
    const pool = questions.filter((q) => q.part === 2)
    if (pool.length) navigate(`/practice/2?q=${pool[Math.floor(Math.random() * pool.length)].id}`)
  }

  const topError = progress?.recurring_errors[0]

  return (
    <div className="page" style={{ maxWidth: 880 }}>
      <section className="pt-4 pt-lg-5 mt-lg-4 mb-4">
        <h1 className="font-display fw-normal mb-1" style={{ fontSize: 'clamp(2.1rem, 5vw, 3.1rem)', lineHeight: 1.15 }}>
          <span className="gradient-text">
            {greeting()}
            {prefs.name ? `, ${prefs.name}` : ''}
          </span>
        </h1>
        <p className="font-display fw-normal text-3 mb-0" style={{ fontSize: 'clamp(1.6rem, 4vw, 2.4rem)', lineHeight: 1.2 }}>
          What shall we practise today?
        </p>
      </section>

      <PathSummary />

      <div className="row g-3 mb-4">
        {SUGGESTIONS.map((s) => (
          <div key={s.to} className="col-6 col-md-4">
            <Link to={s.to} className="suggestion">
              <div>
                <div className="fw-medium">{s.title}</div>
                <div className="small text-2 mt-1">{s.note}</div>
              </div>
              <span className="suggestion-icon">
                <i className={`bi ${s.icon}`} aria-hidden="true" />
              </span>
            </Link>
          </div>
        ))}
      </div>

      <div className="position-relative mb-5">
        <div className="pill-input">
          <i className="bi bi-search text-2" aria-hidden="true" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Find a topic: travel, technology, a person who inspired you…"
            aria-label="Search practice topics"
          />
          <button className="btn btn-dark" onClick={surprise} disabled={!questions.length}>
            <i className="bi bi-shuffle me-1" aria-hidden="true" />
            Surprise me
          </button>
        </div>
        {query.trim().length >= 2 && (
          <div className="panel mt-2 p-2 position-absolute w-100 shadow-sm" style={{ zIndex: 5 }}>
            {matches.length === 0 ? (
              <div className="p-3 text-2">No topics match “{query}”. Try a broader word, such as “work” or “city”.</div>
            ) : (
              matches.map((m) => (
                <Link key={m.id} to={`/practice/${m.part}?q=${m.id}`} className="list-row px-3 rounded-3 border-0">
                  <span className="chip">{PART_LABEL[m.part].split(' · ')[0]}</span>
                  <span className="flex-grow-1">{m.text}</span>
                  <i className="bi bi-arrow-right text-3" aria-hidden="true" />
                </Link>
              ))
            )}
          </div>
        )}
      </div>

      {latest && (
        <section className="mb-4">
          <div className="d-flex align-items-center justify-content-between mb-2">
            <h2 className="h5 font-display mb-0">Your last answer</h2>
            <Link to={`/report/${latest.id}`} className="small">
              Open report <i className="bi bi-arrow-right" aria-hidden="true" />
            </Link>
          </div>
          <Link to={`/report/${latest.id}`} className="soft-card d-block text-reset">
            <div className="small text-2 mb-1">{PART_LABEL[latest.part]}</div>
            <div className="fw-medium mb-3">{latest.question_text}</div>
            <div className="d-flex flex-wrap gap-2">
              {CRITERIA.map((c) => (
                <span key={c.key} className={`chip chip-c c-${c.key}`}>
                  <i className={`bi ${c.icon}`} aria-hidden="true" />
                  {c.short} {band(latest.bands[c.key])}
                </span>
              ))}
            </div>
          </Link>
        </section>
      )}

      {progress && progress.totals.answers > 0 && (
        <section className="row g-3">
          <div className="col-md-6">
            <div className="panel h-100">
              <div className="text-2 small">Practice streak</div>
              <div className="font-display" style={{ fontSize: '2rem' }}>
                {progress.totals.streak_days} {progress.totals.streak_days === 1 ? 'day' : 'days'}
              </div>
              <div className="small text-2">
                {progress.totals.answers} answers · {progress.totals.minutes_spoken} minutes spoken
              </div>
            </div>
          </div>
          <div className="col-md-6">
            <div className="panel h-100">
              <div className="text-2 small">Most frequent grammar pattern lately</div>
              {topError ? (
                <>
                  <div className="font-display" style={{ fontSize: '1.5rem' }}>
                    {errorLabel(topError.error_type)}
                  </div>
                  <div className="small text-2">
                    {topError.count} times in your last {progress.recurring_window} answers.{' '}
                    <Link to="/progress">See all patterns</Link>
                  </div>
                </>
              ) : (
                <div className="small text-2 mt-1">Appears once the language check has reviewed a few answers.</div>
              )}
            </div>
          </div>
        </section>
      )}
    </div>
  )
}
