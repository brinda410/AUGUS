import { useEffect, useRef, useState } from 'react'
import { Alert, Button, Spinner } from 'react-bootstrap'
import { useNavigate } from 'react-router-dom'
import SpeakingPanel from '../components/SpeakingPanel'
import { ErrorState, Loading } from '../components/ui'
import { api } from '../lib/api'
import { usePrefs } from '../lib/settings'
import { speak } from '../lib/tts'
import type { Question } from '../lib/types'

function shuffle<T>(items: T[]) {
  return [...items].sort(() => Math.random() - 0.5)
}

async function buildTest(): Promise<Question[]> {
  const [p1, p2] = await Promise.all([api.questions({ part: 1 }), api.questions({ part: 2 })])
  const topics = shuffle([...new Set(p1.map((q) => q.topic))]).slice(0, 2)
  const part1 = topics.flatMap((t) => p1.filter((q) => q.topic === t).slice(0, 2))
  const card = shuffle(p2)[0]
  const part3 = (await api.questions({ follow_up_of: card.id })).slice(0, 3)
  return [...part1, card, ...part3]
}

const INTROS: Record<number, string> = {
  1: 'In this first part, I’d like to ask you some questions about yourself.',
  2: 'Now I’m going to give you a topic, and I’d like you to talk about it for one to two minutes. You have one minute to think about what you’re going to say.',
  3: 'We’ve been talking about this topic. I’d like to discuss with you some more general questions related to it.',
}

export default function MockTest() {
  const navigate = useNavigate()
  const [prefs] = usePrefs()
  const [plan, setPlan] = useState<Question[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [step, setStep] = useState(-1) // -1 = intro screen
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [finishing, setFinishing] = useState(false)
  const [failures, setFailures] = useState(0)
  const uploads = useRef<Promise<unknown>[]>([])
  const [introDone, setIntroDone] = useState<Record<number, boolean>>({})

  useEffect(() => {
    buildTest().then(setPlan).catch((e) => setError(e.message))
  }, [])

  const current = plan && step >= 0 ? plan[step] : null

  // Examiner introduces each new part before its first question
  useEffect(() => {
    if (!current || introDone[current.part]) return
    const first = plan!.findIndex((q) => q.part === current.part) === step
    if (!first) {
      setIntroDone((d) => ({ ...d, [current.part]: true }))
      return
    }
    const intro = prefs.readAloud ? speak(INTROS[current.part]) : Promise.resolve()
    intro.then(() => setIntroDone((d) => ({ ...d, [current.part]: true })))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id])

  const start = async () => {
    try {
      const s = await api.createSession('mock')
      setSessionId(s.id)
      setStep(0)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start the test.')
    }
  }

  const onAnswer = async (audio: Blob) => {
    const q = current!
    uploads.current.push(api.submitAttempt(audio, q.id, sessionId!).catch(() => setFailures((f) => f + 1)))
    if (step + 1 < plan!.length) {
      setStep(step + 1)
    } else {
      setFinishing(true)
      await Promise.all(uploads.current)
      navigate(`/session/${sessionId}`)
    }
  }

  if (error) return <div className="page"><ErrorState message={error} onRetry={() => location.reload()} /></div>
  if (!plan) return <div className="page"><Loading label="Preparing your test" /></div>

  if (step === -1) {
    return (
      <div className="page" style={{ maxWidth: 720 }}>
        <div className="stage pt-5">
          <span className="chip"><i className="bi bi-stopwatch" aria-hidden="true" /> About 12 minutes</span>
          <h1 className="font-display fw-normal gradient-text" style={{ fontSize: 'clamp(2rem, 5vw, 2.8rem)' }}>Full mock speaking test</h1>
          <p className="text-2" style={{ maxWidth: 520 }}>
            The examiner asks {plan.filter((q) => q.part === 1).length} Part 1 questions, gives you a Part 2 cue card with one
            minute to prepare, then asks {plan.filter((q) => q.part === 3).length} Part 3 questions on the same theme. Answers
            are analysed in the background, and you get one combined report at the end.
          </p>
          <div className="soft-card text-start w-100" style={{ maxWidth: 520 }}>
            <div className="fw-medium mb-2">Before you start</div>
            <ul className="mb-0 ps-3 text-2">
              <li>Find a quiet room and use headphones if the examiner voice echoes.</li>
              <li>Speak as you would to a real examiner: full answers, reasons and examples.</li>
              <li>Tap the microphone to finish each answer. Part 2 stops automatically at two minutes.</li>
            </ul>
          </div>
          <Button variant="dark" size="lg" onClick={start}>
            Begin test
          </Button>
        </div>
      </div>
    )
  }

  if (finishing) {
    return (
      <div className="page">
        <div className="stage py-5" role="status">
          <Spinner />
          <h2 className="h4 font-display fw-normal">Putting your report together</h2>
          <p className="text-2">Finishing the analysis of your last answers.</p>
        </div>
      </div>
    )
  }

  const partSteps = plan.map((q, i) => ({ q, i }))
  return (
    <div className="page">
      <div className="d-flex align-items-center justify-content-between mt-3">
        <div className="step-dots" aria-label={`Question ${step + 1} of ${plan.length}`}>
          {partSteps.map(({ i }) => (
            <span key={i} className={i < step ? 'done' : i === step ? 'now' : ''} />
          ))}
        </div>
        <span className="small text-2">
          Question {step + 1} of {plan.length}
        </span>
      </div>
      {failures > 0 && (
        <Alert variant="warning" className="rounded-4 mt-3">
          {failures} answer(s) couldn’t be analysed. The test continues; those answers will be missing from the report.
        </Alert>
      )}
      {current && introDone[current.part] ? (
        <SpeakingPanel key={current.id} question={current} onSubmit={onAnswer} autoFlow showText={prefs.showQuestionText} />
      ) : (
        <div className="stage py-5">
          <div className="orb-wrap"><div className="orb-glow" /><div className="orb idle"><i className="bi bi-person-video3" aria-hidden="true" /></div></div>
          <p className="text-2" style={{ maxWidth: 520 }}>{current ? INTROS[current.part] : ''}</p>
        </div>
      )}
    </div>
  )
}
