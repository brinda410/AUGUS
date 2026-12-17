import { useCallback, useEffect, useState } from 'react'
import { Button, Spinner } from 'react-bootstrap'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import SpeakingPanel from '../components/SpeakingPanel'
import { ErrorState, Loading, PageTitle, useToast } from '../components/ui'
import { api } from '../lib/api'
import type { Question } from '../lib/types'

const PARTS = [
  { part: 1, title: 'Part 1 · Interview', body: 'Short questions about you, your home, work or studies and everyday topics.', icon: 'bi-chat-dots' },
  { part: 2, title: 'Part 2 · Long turn', body: 'A cue card, one minute to prepare, then speak for up to two minutes.', icon: 'bi-card-text' },
  { part: 3, title: 'Part 3 · Discussion', body: 'Abstract questions that ask you to explain, compare and justify opinions.', icon: 'bi-people' },
]

export function Analysing() {
  return (
    <div className="stage py-5" role="status" aria-live="polite">
      <Spinner />
      <h2 className="h4 font-display fw-normal mb-0">Listening to your answer</h2>
      <p className="text-2 mb-0" style={{ maxWidth: 460 }}>
        Transcribing word by word, measuring pauses and vocabulary, then checking grammar. This usually takes under a
        minute. The first answer after starting the server takes longer while the speech model loads.
      </p>
    </div>
  )
}

export default function Practice() {
  const { part } = useParams()
  const [search, setSearch] = useSearchParams()
  const navigate = useNavigate()
  const toast = useToast()
  const partNum = Number(part)
  const [questions, setQuestions] = useState<Question[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [analysing, setAnalysing] = useState(false)

  const load = useCallback(() => {
    if (![1, 2, 3].includes(partNum)) return
    setError(null)
    api.questions({ part: partNum }).then(setQuestions).catch((e) => setError(e.message))
  }, [partNum])

  useEffect(load, [load])

  const current = questions?.find((q) => q.id === search.get('q')) ?? null
  const pickAnother = useCallback(() => {
    if (!questions) return
    const pool = questions.filter((q) => q.id !== current?.id)
    const next = pool[Math.floor(Math.random() * pool.length)]
    if (next) setSearch({ q: next.id }, { replace: true })
  }, [questions, current, setSearch])

  useEffect(() => {
    if (questions && questions.length && !current) pickAnother()
  }, [questions, current, pickAnother])

  if (!part) {
    return (
      <div className="page">
        <PageTitle title="Practice" subtitle="Pick a part of the speaking test. Every answer gets its own report." />
        <div className="row g-3">
          {PARTS.map((p) => (
            <div key={p.part} className="col-md-4">
              <Link to={`/practice/${p.part}`} className="suggestion" style={{ minHeight: 190 }}>
                <div>
                  <div className="fw-medium fs-5 font-display">{p.title}</div>
                  <div className="text-2 mt-2">{p.body}</div>
                </div>
                <span className="suggestion-icon">
                  <i className={`bi ${p.icon}`} aria-hidden="true" />
                </span>
              </Link>
            </div>
          ))}
        </div>
      </div>
    )
  }

  if (![1, 2, 3].includes(partNum)) {
    return (
      <div className="page">
        <ErrorState message="That part doesn’t exist. IELTS Speaking has Parts 1, 2 and 3." />
      </div>
    )
  }

  if (error) return <div className="page"><ErrorState message={error} onRetry={load} /></div>
  if (!questions) return <div className="page"><Loading label="Loading questions" /></div>

  if (!current) return <div className="page"><Loading label="Choosing a question" /></div>

  const submit = async (audio: Blob) => {
    setAnalysing(true)
    try {
      const attempt = await api.submitAttempt(audio, current.id)
      navigate(`/report/${attempt.id}`)
    } catch (e) {
      setAnalysing(false)
      toast(e instanceof Error ? e.message : 'Could not analyse your answer.', 'danger')
    }
  }

  return (
    <div className="page">
      <div className="d-flex justify-content-between align-items-center mt-2">
        <Link to="/practice" className="btn btn-soft btn-sm">
          <i className="bi bi-arrow-left me-1" aria-hidden="true" />
          All parts
        </Link>
        {!analysing && (
          <Button variant="link" className="text-decoration-none" onClick={pickAnother}>
            <i className="bi bi-arrow-repeat me-1" aria-hidden="true" />
            Another question
          </Button>
        )}
      </div>
      {analysing ? <Analysing /> : <SpeakingPanel key={current.id} question={current} onSubmit={submit} />}
    </div>
  )
}
