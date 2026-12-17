import { useEffect, useMemo, useRef, useState } from 'react'
import { Alert, Modal, OverlayTrigger, Popover, Spinner } from 'react-bootstrap'
import { api } from '../lib/api'
import { clock, CRITERIA } from '../lib/format'
import type { Attempt, BandRange, Bands, GrammarIssue, RetryResult } from '../lib/types'
import { useRecorder } from '../lib/useRecorder'
import { useToast } from './ui'

/* ------------------------------------------------------------------ Bands */

function RangeBar({ range }: { range: BandRange }) {
  const left = (range.low / 9) * 100
  const width = Math.max(((range.high - range.low) / 9) * 100, 3)
  return (
    <div className="range-track mt-2" role="img" aria-label={`Estimated range ${range.low} to ${range.high} out of 9`}>
      <div className="range-fill" style={{ left: `${left}%`, width: `${width}%` }} />
    </div>
  )
}

export function HowScored({ bands }: { bands: Bands }) {
  const pop = (
    <Popover style={{ maxWidth: 360 }}>
      <Popover.Body>
        <div className="fw-medium mb-1">How these estimates work</div>
        <div className="small text-2">
          Each range comes from measurements of this recording (speech rate, pauses, fillers, word variety, recognition
          confidence, pitch, linking devices, complex structures, answer relevance), a pronunciation model trained on expert
          scores and, when the language check is on, verified grammar and vocabulary issues. Version <code>{bands.version}</code>.
          The mapping to IELTS bands is not calibrated against official results, so treat it as a guide to direction, not a test
          result.
        </div>
      </Popover.Body>
    </Popover>
  )
  return (
    <OverlayTrigger trigger={['click', 'focus']} rootClose placement="bottom" overlay={pop}>
      <button className="btn btn-link btn-sm text-decoration-none text-2 p-0">
        <i className="bi bi-info-circle me-1" aria-hidden="true" />
        Estimated · not an official score
      </button>
    </OverlayTrigger>
  )
}

export function BandGrid({ bands }: { bands: Bands }) {
  return (
    <div className="row g-3">
      {CRITERIA.map((c) => {
        const range = bands[c.key]
        return (
          <div key={c.key} className="col-6 col-xl-3">
            <div className={`band-card c-${c.key}`}>
              <div className="d-flex align-items-center gap-2 band-label small">
                <i className={`bi ${c.icon}`} aria-hidden="true" />
                {c.short}
              </div>
              {range ? (
                <>
                  <div className="band-value mt-2 tabular">
                    {range.low.toFixed(1)}–{range.high.toFixed(1)}
                  </div>
                  <RangeBar range={range} />
                  <div className="small mt-2" style={{ color: 'var(--c-text)' }}>
                    From {range.basis?.join(', ')}
                    {range.confidence === 'low' && <span className="d-block text-3">Low confidence: wider range</span>}
                  </div>
                </>
              ) : (
                <div className="small mt-2" style={{ color: 'var(--c-text)' }}>
                  {c.key === 'grammar' ? 'Needs the language check (add a Gemini key in backend/.env).' : 'Not enough speech to estimate.'}
                </div>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

/* ------------------------------------------------------------------ Transcript player */

function norm(t: string) {
  return t.toLowerCase().replace(/[’]/g, "'").replace(/[^a-z']/g, '')
}
const FILLERS = new Set(['um', 'umm', 'uh', 'uhh', 'uhm', 'er', 'erm', 'ah', 'ahh', 'hmm', 'mm', 'mhm'])

export function TranscriptPlayer({ attempt }: { attempt: Attempt }) {
  const audioRef = useRef<HTMLAudioElement>(null)
  const [time, setTime] = useState(0)
  const [duration, setDuration] = useState(attempt.duration_s)
  const [playing, setPlaying] = useState(false)
  const [audioError, setAudioError] = useState(false)

  const pauseAfter = useMemo(() => {
    const map = new Map<number, number>()
    for (const p of attempt.metrics.pauses ?? []) if (p.duration >= 0.5) map.set(p.after_index, p.duration)
    return map
  }, [attempt])

  const errorIndices = useMemo(() => {
    const marks = new Set<number>()
    const toks = attempt.words.map((w) => norm(w.text))
    for (const g of attempt.feedback?.grammar ?? []) {
      const q = g.quote.split(/\s+/).map(norm).filter(Boolean)
      if (!q.length) continue
      for (let i = 0; i + q.length <= toks.length; i++) {
        let j = 0
        let k = i
        while (j < q.length && k < toks.length) {
          if (!toks[k]) {
            k++
            continue
          }
          if (toks[k] !== q[j]) break
          j++
          k++
        }
        if (j === q.length) for (let m = i; m < k; m++) marks.add(m)
      }
    }
    return marks
  }, [attempt])

  const seek = (t: number) => {
    const el = audioRef.current
    if (!el) return
    el.currentTime = t
    el.play().catch(() => setAudioError(true))
  }

  const toggle = () => {
    const el = audioRef.current
    if (!el) return
    if (el.paused) el.play().catch(() => setAudioError(true))
    else el.pause()
  }

  if (attempt.has_audio === false) {
    return (
      <div>
        <Alert variant="light" className="rounded-4 border py-2 small">
          No recording is stored for this answer (sample data, or deleted after the retention period). The transcript is below.
        </Alert>
        <p className="transcript mb-0">{attempt.transcript}</p>
      </div>
    )
  }

  return (
    <div>
      <audio
        ref={audioRef}
        src={api.audioUrl(attempt.id)}
        preload="metadata"
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => Number.isFinite(e.currentTarget.duration) && setDuration(e.currentTarget.duration)}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onError={() => setAudioError(true)}
      />
      <div className="player mb-3">
        <button className="play-btn" onClick={toggle} aria-label={playing ? 'Pause recording' : 'Play recording'}>
          <i className={`bi ${playing ? 'bi-pause-fill' : 'bi-play-fill'}`} aria-hidden="true" />
        </button>
        <input
          type="range"
          className="scrub"
          min={0}
          max={duration || 1}
          step={0.1}
          value={Math.min(time, duration)}
          onChange={(e) => seek(Number(e.target.value))}
          aria-label="Recording position"
        />
        <span className="small text-2 tabular">
          {clock(time)} / {clock(duration)}
        </span>
      </div>
      {audioError && <Alert variant="warning" className="rounded-4 py-2 small">The recording couldn’t be played in this browser.</Alert>}

      <div className="d-flex flex-wrap gap-2 mb-3 small">
        <span className="chip">
          <i className="bi bi-hand-index" aria-hidden="true" /> Click any word to hear it
        </span>
        <span className="chip c-fluency chip-c">pause ≥ 1 s</span>
        <span className="chip c-grammar chip-c">filler</span>
        <span className="chip c-pronunciation chip-c">unclear word</span>
        {attempt.feedback && <span className="chip c-grammar chip-c">grammar issue</span>}
      </div>

      <p className="transcript mb-0">
        {attempt.words.length === 0 && <span className="text-2">No speech was detected in this recording.</span>}
        {attempt.words.map((w, i) => {
          const cls = ['w']
          if (time >= w.start && time < w.end + 0.05 && playing) cls.push('current')
          if (FILLERS.has(norm(w.text))) cls.push('filler')
          else if (w.probability < 0.5) cls.push('unclear')
          if (errorIndices.has(i)) cls.push('error')
          const pause = pauseAfter.get(i)
          return (
            <span key={i}>
              <span
                className={cls.join(' ')}
                role="button"
                tabIndex={0}
                onClick={() => seek(w.start)}
                onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), seek(w.start))}
                title={w.probability < 0.5 ? 'The recogniser was unsure about this word' : undefined}
              >
                {w.text}
              </span>
              {pause !== undefined && (
                <span className={`pause ${pause >= 1 ? 'long' : ''}`} aria-label={`pause ${pause.toFixed(1)} seconds`}>
                  <i className="bi bi-pause-fill" aria-hidden="true" />
                  {pause.toFixed(1)}s
                </span>
              )}{' '}
            </span>
          )
        })}
      </p>
    </div>
  )
}

/* ------------------------------------------------------------------ Metrics */

export function Metric({ value, label, hint }: { value: string; label: string; hint?: string }) {
  return (
    <div className="metric" title={hint}>
      <div className="metric-value">{value}</div>
      <div className="metric-label">{label}</div>
    </div>
  )
}

/* ------------------------------------------------------------------ Say it again */

export function SayItAgain({ attemptId, issue, show, onHide }: { attemptId: string; issue: GrammarIssue; show: boolean; onHide: () => void }) {
  const recorder = useRecorder()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<RetryResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (show) {
      setResult(null)
      setError(null)
    }
  }, [show])

  const onMic = async () => {
    if (recorder.state === 'recording') {
      const blob = await recorder.stop()
      if (blob.size === 0) return
      setBusy(true)
      setError(null)
      try {
        const r = await api.retry(attemptId, blob, issue.corrected_sentence, issue.correction)
        setResult(r)
        if (r.passed) toast('Fixed. That correction is now in your speech.')
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Could not check your recording.')
      } finally {
        setBusy(false)
      }
    } else {
      setResult(null)
      await recorder.start()
    }
  }

  return (
    <Modal show={show} onHide={onHide} centered>
      <Modal.Body className="p-4">
        <div className="d-flex justify-content-between align-items-start mb-2">
          <h2 className="h5 font-display mb-0">Say it again</h2>
          <button className="icon-btn" style={{ width: 36, height: 36 }} onClick={onHide} aria-label="Close">
            <i className="bi bi-x-lg" aria-hidden="true" />
          </button>
        </div>
        <p className="text-2 mb-3">Read the corrected sentence aloud. AUGUS checks that the fix is in what you say.</p>
        <div className="soft-card fs-5 mb-3">{issue.corrected_sentence}</div>

        <div className="d-flex flex-column align-items-center gap-2 my-3">
          <div className="orb-wrap" style={{ width: 120, height: 120 }}>
            <div className="orb-glow" style={{ inset: 8, transform: `scale(${recorder.state === 'recording' ? 1 + recorder.level : 0.8})` }} />
            <button
              className={`orb ${recorder.state === 'recording' ? '' : 'idle'}`}
              style={{ width: 80, height: 80, fontSize: '1.6rem' }}
              onClick={onMic}
              disabled={busy || recorder.state === 'requesting'}
              aria-label={recorder.state === 'recording' ? 'Stop and check' : 'Start recording'}
            >
              {busy ? <Spinner size="sm" /> : <i className={`bi ${recorder.state === 'recording' ? 'bi-stop-fill' : 'bi-mic-fill'}`} aria-hidden="true" />}
            </button>
          </div>
          <div className="small text-2">{recorder.state === 'recording' ? `Recording ${clock(recorder.elapsed)} · tap to check` : busy ? 'Checking…' : 'Tap and read the sentence'}</div>
        </div>

        {recorder.error && <Alert variant="danger" className="rounded-4">{recorder.error}</Alert>}
        {error && <Alert variant="danger" className="rounded-4">{error}</Alert>}
        {result && (
          <div className={`rounded-4 p-3 ${result.passed ? 'bg-success-subtle' : 'bg-warning-subtle'}`}>
            <div className="fw-medium mb-1">
              <i className={`bi ${result.passed ? 'bi-check-circle' : 'bi-arrow-repeat'} me-2`} aria-hidden="true" />
              {result.passed ? 'Correct' : result.fix_present ? 'Close. A few words differ.' : `The fix “${issue.correction}” wasn’t heard yet`}
            </div>
            <div>
              {result.diff.map((d, i) => (
                <span key={i} className={`diff-${d.status}`}>
                  {d.word}{' '}
                </span>
              ))}
            </div>
            <div className="small text-2 mt-1">Match {Math.round(result.match * 100)}%</div>
          </div>
        )}
      </Modal.Body>
    </Modal>
  )
}

/* ------------------------------------------------------------------ Rewrite */

export function RewriteBlock({ attempt }: { attempt: Attempt }) {
  const fb = attempt.feedback!
  const marked = useMemo(() => {
    let parts: (string | { text: string })[] = [fb.rewrite]
    for (const change of fb.rewrite_changes) {
      const target = change.improved.trim()
      if (!target) continue
      parts = parts.flatMap((p) => {
        if (typeof p !== 'string') return [p]
        const idx = p.toLowerCase().indexOf(target.toLowerCase())
        if (idx < 0) return [p]
        return [p.slice(0, idx), { text: p.slice(idx, idx + target.length) }, p.slice(idx + target.length)]
      })
    }
    return parts
  }, [fb])

  return (
    <div>
      <p className="fs-6 lh-lg mb-4">
        {marked.map((p, i) => (typeof p === 'string' ? <span key={i}>{p}</span> : <mark key={i} className="rewrite-change">{p.text}</mark>))}
      </p>
      <div className="d-flex flex-column gap-3">
        {fb.rewrite_changes.map((c, i) => {
          const meta = CRITERIA.find((x) => x.key === c.criterion)
          return (
            <div key={i} className="d-flex gap-3 align-items-start">
              <span className={`chip chip-c c-${c.criterion}`} style={{ minWidth: 104, justifyContent: 'center' }}>
                {meta?.short ?? c.criterion}
              </span>
              <div>
                <div>
                  <span className="text-decoration-line-through text-3">{c.original}</span>
                  <i className="bi bi-arrow-right mx-2 text-3" aria-hidden="true" />
                  <span className="fw-medium">{c.improved}</span>
                </div>
                <div className="small text-2">{c.why}</div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
