import { useEffect, useRef, useState } from 'react'
import { Alert, Button } from 'react-bootstrap'
import { clock, PART_LABEL } from '../lib/format'
import { loadPrefs } from '../lib/settings'
import { speak, stopSpeaking, ttsSupported } from '../lib/tts'
import type { Question } from '../lib/types'
import { useRecorder } from '../lib/useRecorder'

export const LIMITS: Record<number, { prep: number; max: number }> = {
  1: { prep: 0, max: 60 },
  2: { prep: 60, max: 120 },
  3: { prep: 0, max: 120 },
}
const MIN_SECONDS = 3

export function CueCard({ question }: { question: Question }) {
  const points = question.bullets.slice(0, -1)
  const explain = question.bullets.at(-1)
  return (
    <div className="cue-card">
      <div className="fw-medium mb-1">{question.text}</div>
      <div className="text-2 small">You should say:</div>
      <ul>
        {points.map((b) => (
          <li key={b}>{b}</li>
        ))}
      </ul>
      {explain && <div>{explain}</div>}
    </div>
  )
}

export default function SpeakingPanel(props: {
  question: Question
  onSubmit: (audio: Blob) => Promise<void> | void
  showText?: boolean
  autoFlow?: boolean // mock test: read aloud, run preparation, start recording automatically
  submitLabel?: string
}) {
  const { question, onSubmit, autoFlow = false } = props
  const limits = LIMITS[question.part]
  const recorder = useRecorder()
  const [phase, setPhase] = useState<'ready' | 'prep' | 'recording' | 'submitting'>('ready')
  const [prepLeft, setPrepLeft] = useState(limits.prep)
  const [tooShort, setTooShort] = useState(false)
  const [notes, setNotes] = useState('')
  const stoppingRef = useRef(false)
  const showText = props.showText ?? true

  // Reset whenever the question changes
  useEffect(() => {
    setPhase('ready')
    setPrepLeft(limits.prep)
    setTooShort(false)
    setNotes('')
    stoppingRef.current = false
    let cancelled = false
    const prefs = loadPrefs()
    if (prefs.readAloud && ttsSupported) {
      const spoken = question.part === 2 ? `Here is your topic. ${question.text}` : question.text
      speak(spoken).then(() => {
        if (!cancelled && autoFlow) begin()
      })
    } else if (autoFlow) {
      begin()
    }
    return () => {
      cancelled = true
      stopSpeaking()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [question.id])

  // Preparation countdown (Part 2)
  useEffect(() => {
    if (phase !== 'prep') return
    if (prepLeft <= 0) {
      startRecording()
      return
    }
    const t = setTimeout(() => setPrepLeft((s) => s - 1), 1000)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase, prepLeft])

  // Auto-stop at the time limit
  useEffect(() => {
    if (phase === 'recording' && recorder.elapsed >= limits.max) finish()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recorder.elapsed, phase])

  function begin() {
    if (limits.prep > 0) setPhase('prep')
    else startRecording()
  }

  async function startRecording() {
    stopSpeaking()
    setTooShort(false)
    const ok = await recorder.start()
    setPhase(ok ? 'recording' : 'ready')
  }

  async function finish() {
    if (stoppingRef.current) return
    stoppingRef.current = true
    const seconds = recorder.elapsed
    const blob = await recorder.stop()
    if (seconds < MIN_SECONDS || blob.size === 0) {
      setTooShort(true)
      setPhase('ready')
      stoppingRef.current = false
      return
    }
    setPhase('submitting')
    try {
      await onSubmit(blob)
    } finally {
      stoppingRef.current = false
    }
  }

  const recording = phase === 'recording'
  const scale = recording ? 1 + recorder.level * 0.35 : 1
  const remaining = limits.max - recorder.elapsed

  return (
    <div className="stage">
      <div className="d-flex gap-2 flex-wrap justify-content-center">
        <span className="chip">{PART_LABEL[question.part]}</span>
        <span className="chip">{question.topic}</span>
      </div>

      {question.part === 2 ? (
        <CueCard question={question} />
      ) : showText ? (
        <h2 className="font-display fw-normal mx-auto" style={{ maxWidth: 620, fontSize: 'clamp(1.35rem, 3vw, 1.75rem)' }}>
          {question.text}
        </h2>
      ) : (
        <p className="text-2">Listen to the examiner’s question.</p>
      )}

      {phase === 'prep' && (
        <>
          <div>
            <div className="timer-big tabular" aria-live="polite">
              {clock(prepLeft)}
            </div>
            <div className="text-2 small mt-1">Preparation time. Make notes, then speak for up to 2 minutes.</div>
          </div>
          <textarea
            className="notes"
            placeholder="Key words: where, who, why it mattered…"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            aria-label="Preparation notes (stay on this device)"
          />
          <Button variant="dark" onClick={startRecording}>
            <i className="bi bi-mic me-2" aria-hidden="true" />
            Start speaking now
          </Button>
        </>
      )}

      {phase !== 'prep' && (
        <>
          <div className="orb-wrap">
            <div className="orb-glow" style={{ transform: `scale(${recording ? 1 + recorder.level * 0.9 : 0.85})`, opacity: recording ? 0.55 : 0.25 }} />
            <button
              className={`orb ${recording ? '' : 'idle'}`}
              style={{ transform: `scale(${scale})` }}
              onClick={recording ? finish : begin}
              disabled={phase === 'submitting' || recorder.state === 'requesting'}
              aria-label={recording ? 'Stop and submit answer' : 'Start speaking'}
            >
              <i className={`bi ${recording ? 'bi-stop-fill' : 'bi-mic-fill'}`} aria-hidden="true" />
            </button>
          </div>

          {recording ? (
            <div>
              <div className="timer-big tabular">{clock(recorder.elapsed)}</div>
              <div className={`small mt-1 ${remaining <= 10 ? 'text-danger' : 'text-2'}`}>
                {remaining <= 10 ? `${Math.ceil(remaining)} seconds left` : `Tap to finish · up to ${clock(limits.max)}`}
              </div>
            </div>
          ) : phase === 'submitting' ? (
            <div className="text-2">Sending your answer…</div>
          ) : (
            <div className="text-2">
              {question.part === 2 ? 'Tap the microphone to start your one minute of preparation' : 'Tap the microphone and answer out loud'}
            </div>
          )}

          {phase !== 'submitting' && notes && question.part === 2 && (
            <div className="cue-card small text-2" style={{ whiteSpace: 'pre-wrap' }}>
              {notes}
            </div>
          )}
        </>
      )}

      {tooShort && (
        <Alert variant="warning" className="rounded-4 mb-0">
          That was under {MIN_SECONDS} seconds, so nothing was sent. Try again and answer in full.
        </Alert>
      )}
      {recorder.error && (
        <Alert variant="danger" className="rounded-4 mb-0">
          {recorder.error}
        </Alert>
      )}

      {ttsSupported && phase === 'ready' && (
        <Button variant="link" className="text-decoration-none" onClick={() => speak(question.part === 2 ? question.text : question.text)}>
          <i className="bi bi-volume-up me-1" aria-hidden="true" />
          Hear the question
        </Button>
      )}
    </div>
  )
}
