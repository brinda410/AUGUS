import { useEffect, useState } from 'react'
import { Alert, Button, Spinner } from 'react-bootstrap'
import { useNavigate } from 'react-router-dom'
import SpeakingPanel from '../components/SpeakingPanel'
import { ErrorState } from '../components/ui'
import { api } from '../lib/api'
import { usePrefs } from '../lib/settings'
import { speak } from '../lib/tts'
import type { MockView, Question } from '../lib/types'

/**
 * The examiner agent (LangGraph, server side) decides every step: which questions, when to
 * move to the next part, and whether to probe a short Part 3 answer with a follow-up.
 * Each answer is analysed before the examiner continues, so follow-ups can use what was said.
 */
export default function MockTest() {
  const navigate = useNavigate()
  const [prefs] = usePrefs()
  const [view, setView] = useState<MockView | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [introSpoken, setIntroSpoken] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)

  const script = view?.script ?? ''
  const question: Question | null = view?.question ?? null
  const intro = question ? script.slice(0, Math.max(0, script.length - question.text.length)).trim() : ''

  // The examiner reads the part introduction, then the question panel takes over.
  useEffect(() => {
    if (!view || view.finished) return
    setIntroSpoken(false)
    if (intro && prefs.readAloud) speak(intro).then(() => setIntroSpoken(true))
    else setIntroSpoken(true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view?.progress.index, view?.session_id])

  useEffect(() => {
    if (view?.finished) {
      if (prefs.readAloud) speak(view.script)
      const t = setTimeout(() => navigate(`/session/${view.session_id}`), 1200)
      return () => clearTimeout(t)
    }
  }, [view?.finished, view, navigate, prefs.readAloud])

  const start = async () => {
    setStarting(true)
    try {
      setView(await api.startMock())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start the test.')
    } finally {
      setStarting(false)
    }
  }

  const onAnswer = async (audio: Blob) => {
    if (!view) return
    setBusy(true)
    setNotice(null)
    try {
      const next = await api.mockAnswer(view.session_id, audio)
      if (next.step?.probe) setNotice('The examiner has a follow-up question.')
      setView(next)
    } catch (e) {
      setNotice(e instanceof Error ? `${e.message} You can try that answer again.` : 'Could not send that answer.')
    } finally {
      setBusy(false)
    }
  }

  const skip = async () => {
    if (!view) return
    setBusy(true)
    try {
      setView(await api.mockSkip(view.session_id))
    } finally {
      setBusy(false)
    }
  }

  if (error) return <div className="page"><ErrorState message={error} onRetry={() => { setError(null); start() }} /></div>

  if (!view) {
    return (
      <div className="page" style={{ maxWidth: 720 }}>
        <div className="stage pt-5">
          <span className="chip"><i className="bi bi-stopwatch" aria-hidden="true" /> About 12 minutes</span>
          <h1 className="font-display fw-normal gradient-text" style={{ fontSize: 'clamp(2rem, 5vw, 2.8rem)' }}>Full mock speaking test</h1>
          <p className="text-2" style={{ maxWidth: 540 }}>
            The AI examiner asks four Part 1 questions on topics you haven’t practised recently, gives you a Part 2 cue card with one
            minute to prepare, then discusses related Part 3 questions, asking a follow-up if an answer is short.
          </p>
          <div className="soft-card text-start w-100" style={{ maxWidth: 540 }}>
            <div className="fw-medium mb-2">Before you start</div>
            <ul className="mb-0 ps-3 text-2">
              <li>Find a quiet room and use headphones if the examiner voice echoes.</li>
              <li>Speak as you would to a real examiner: full answers, reasons and examples.</li>
              <li>Tap the microphone to finish each answer. Part 2 stops automatically at two minutes.</li>
            </ul>
          </div>
          <Button variant="dark" size="lg" onClick={start} disabled={starting}>
            {starting && <Spinner size="sm" className="me-2" />}Begin test
          </Button>
        </div>
      </div>
    )
  }

  if (view.finished) {
    return (
      <div className="page">
        <div className="stage py-5" role="status">
          <Spinner />
          <h2 className="h4 font-display fw-normal">{view.script}</h2>
          <p className="text-2">Opening your report…</p>
        </div>
      </div>
    )
  }

  const { index, total, part } = view.progress
  return (
    <div className="page">
      <div className="d-flex align-items-center justify-content-between mt-3 gap-2 flex-wrap">
        <div className="step-dots" aria-label={`Question ${index + 1} of ${total}`}>
          {Array.from({ length: total }, (_, i) => <span key={i} className={i < index ? 'done' : i === index ? 'now' : ''} />)}
        </div>
        <span className="small text-2">Part {part} · question {index + 1} of {total}</span>
      </div>
      {notice && <Alert variant="light" className="rounded-4 border mt-3 mb-0">{notice}</Alert>}
      {busy ? (
        <div className="stage py-5" role="status">
          <Spinner />
          <p className="text-2">The examiner is listening to your answer…</p>
        </div>
      ) : question && introSpoken ? (
        <>
          <SpeakingPanel key={`${view.session_id}-${index}`} question={question} onSubmit={onAnswer} autoFlow showText={prefs.showQuestionText} />
          <div className="text-center">
            <Button variant="link" className="text-decoration-none text-3 small" onClick={skip}>Skip this question</Button>
          </div>
        </>
      ) : (
        <div className="stage py-5">
          <div className="orb-wrap"><div className="orb-glow" /><div className="orb idle"><i className="bi bi-person-video3" aria-hidden="true" /></div></div>
          <p className="text-2" style={{ maxWidth: 520 }}>{intro}</p>
        </div>
      )}
    </div>
  )
}
