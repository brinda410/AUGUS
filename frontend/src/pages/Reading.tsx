import { useEffect, useMemo, useRef, useState } from 'react'
import { Alert, Button, Form, ProgressBar } from 'react-bootstrap'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ErrorState, Loading, PageTitle, useToast } from '../components/ui'
import { api } from '../lib/api'
import { clock, when } from '../lib/format'
import { speak, stopSpeaking, ttsSupported } from '../lib/tts'
import type { Passage, PassageList, ReadingAttempt, ReadingLevelKey, ReadingSummary } from '../lib/types'
import { useRecorder } from '../lib/useRecorder'

const MAX_SECONDS = 240
const LEVEL_TONE: Record<ReadingLevelKey, string> = {
  beginner: 'var(--ag-fluency)',
  intermediate: 'var(--ag-lexical)',
  upper: 'var(--ag-grammar)',
  advanced: 'var(--ag-pronunciation)',
}

/* ------------------------------------------------------------------ passage list */

const IDEAS = [
  'a poem about the monsoon',
  'a funny story about a lost cat',
  'a job interview conversation',
  'a news report on electric cars',
  'a wedding toast for my best friend',
  'a letter to my grandmother',
  'a short story set in London',
  'an article about sleep and memory',
]

function WritePassage({ suggested, writer }: { suggested: ReadingLevelKey; writer: PassageList['writer'] }) {
  const [request, setRequest] = useState('')
  const [level, setLevel] = useState<string>('')
  const [useWords, setUseWords] = useState(true)
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const toast = useToast()

  async function write(text: string) {
    if (text.trim().length < 2) return
    setBusy(true)
    try {
      const p = await api.writePassage(text.trim(), level || undefined, useWords)
      navigate(`/reading/${p.id}`)
    } catch (e) {
      toast((e as Error).message, 'danger')
      setBusy(false)
    }
  }

  return (
    <section className="write-panel mb-4">
      <div className="d-flex align-items-center gap-2 mb-2">
        <i className="bi bi-stars fs-5" aria-hidden="true" />
        <h2 className="h5 mb-0">Write me something to read</h2>
      </div>
      <p className="small text-2 mb-2">
        Ask for any genre or topic: a poem, a story, a conversation, a speech. AUGUS writes it in British English at your level, then scores you
        reading it aloud word by word.
      </p>
      <Form
        onSubmit={(e) => {
          e.preventDefault()
          write(request)
        }}
        className="d-flex flex-wrap gap-2 mb-2"
      >
        <Form.Control
          className="flex-grow-1"
          style={{ minWidth: 240 }}
          value={request}
          onChange={(e) => setRequest(e.target.value)}
          placeholder="e.g. a poem about the sea"
          maxLength={200}
          aria-label="What would you like to read?"
        />
        <Form.Select value={level} onChange={(e) => setLevel(e.target.value)} style={{ maxWidth: 230 }} aria-label="Level">
          <option value="">Level: auto ({suggested})</option>
          <option value="beginner">Beginner (A2)</option>
          <option value="intermediate">Intermediate (B1)</option>
          <option value="upper">Upper-intermediate (B2)</option>
          <option value="advanced">Advanced (C1)</option>
        </Form.Select>
        <Button type="submit" variant="dark" disabled={busy || request.trim().length < 2}>
          {busy ? <><span className="spinner-border spinner-border-sm me-1" />Writing…</> : 'Write it'}
        </Button>
      </Form>
      <Form.Check
        type="switch"
        id="use-words"
        className="small mb-2"
        label="Include my daily words, so I practise them in context"
        checked={useWords}
        onChange={(e) => setUseWords(e.target.checked)}
      />
      <div className="d-flex flex-wrap gap-1">
        {IDEAS.map((i) => (
          <button key={i} className="chip chip-soft border-0" disabled={busy} onClick={() => write(i)}>{i}</button>
        ))}
      </div>
      {writer === 'library' && (
        <div className="small text-3 mt-2">
          <i className="bi bi-info-circle me-1" aria-hidden="true" />
          No Gemini key is set, so you get the closest piece from the AUGUS library. Add a free key (GEMINI_API_KEY in backend/.env) to get a
          brand-new piece on any topic.
        </div>
      )}
    </section>
  )
}

function PassageCard({ p, recommended, onDelete }: { p: Passage; recommended: boolean; onDelete?: () => void }) {
  return (
    <Link to={`/reading/${p.id}`} className="passage-card">
      <div className="d-flex align-items-center gap-2 mb-1">
        <span className="chip" style={{ color: LEVEL_TONE[p.level] }}>{p.cefr}</span>
        {p.kind && <span className="chip chip-soft text-capitalize">{p.kind}</span>}
        {recommended && <span className="chip chip-accent">Up next</span>}
        {onDelete && (
          <button
            className="link-btn ms-1"
            aria-label={`Delete ${p.title}`}
            onClick={(e) => {
              e.preventDefault()
              onDelete()
            }}
          >
            <i className="bi bi-trash" aria-hidden="true" />
          </button>
        )}
        <span className="ms-auto small text-3">{p.word_count} words</span>
      </div>
      <div className="fw-medium">{p.title}</div>
      <div className="small text-2 mb-2">{p.custom && p.request ? `“${p.request}”` : p.focus}</div>
      {p.best != null ? (
        <div className="d-flex align-items-center gap-2">
          <ProgressBar now={p.best} className="flex-grow-1" style={{ height: 6 }} variant={p.best >= 85 ? 'success' : 'primary'} />
          <span className="small tabular">{p.best}</span>
        </div>
      ) : (
        <div className="small text-3">Not read yet</div>
      )}
    </Link>
  )
}

export function ReadingHome() {
  const [data, setData] = useState<PassageList | null>(null)
  const [history, setHistory] = useState<ReadingSummary[]>([])
  const [error, setError] = useState<string | null>(null)
  const toast = useToast()
  const load = () => {
    setError(null)
    Promise.all([api.passages(), api.readings(undefined, 12)])
      .then(([d, h]) => {
        setData(d)
        setHistory(h)
      })
      .catch((e) => setError(e.message))
  }
  useEffect(load, [])
  if (error) return <ErrorState message={error} onRetry={load} />
  if (!data) return <Loading />
  const removePassage = async (id: string) => {
    await api.deletePassage(id).catch((e) => toast(e.message, 'danger'))
    load()
  }
  const removeReading = async (id: string) => {
    await api.deleteReading(id).catch((e) => toast(e.message, 'danger'))
    setHistory((h) => h.filter((x) => x.id !== id))
  }
  return (
    <div className="page">
      <PageTitle
        title="Reading aloud"
        subtitle="Read graded passages out loud. AUGUS checks every word against the text and scores accuracy, pace, phrasing, clarity and expression."
      />
      <WritePassage suggested={data.suggested_level} writer={data.writer} />
      {data.custom.length > 0 && (
        <section className="mb-4">
          <h2 className="h5 mb-2">Written for you</h2>
          <div className="passage-grid">
            {data.custom.map((p) => <PassageCard key={p.id} p={p} recommended={false} onDelete={() => removePassage(p.id)} />)}
          </div>
        </section>
      )}
      {data.levels.map((level) => (
        <section key={level.key} className="mb-4">
          <div className="d-flex align-items-baseline gap-2 mb-2">
            <h2 className="h5 mb-0">{level.label}</h2>
            <span className="small text-3">CEFR {level.cefr} · target {level.target_wpm} words per minute</span>
          </div>
          <div className="passage-grid">
            {data.passages.filter((p) => p.level === level.key).map((p) => (
              <PassageCard key={p.id} p={p} recommended={p.id === data.recommended} />
            ))}
          </div>
        </section>
      ))}
      {history.length > 0 && (
        <section>
          <div className="d-flex align-items-baseline gap-2">
            <h2 className="h5">Recent readings</h2>
            <Link to="/settings#storage" className="small ms-auto">Manage recordings</Link>
          </div>
          <div className="soft-card p-2">
            {history.map((h) => (
              <Link key={h.id} to={`/reading/result/${h.id}`} className="list-row">
                <span className="flex-grow-1 text-truncate">{h.title}</span>
                <span className="small text-3 d-none d-sm-inline">{when(h.created_at)}</span>
                <span className="score-pill">{h.overall}</span>
                <button
                  className="link-btn"
                  aria-label={`Delete reading of ${h.title}`}
                  onClick={(e) => {
                    e.preventDefault()
                    removeReading(h.id)
                  }}
                >
                  <i className="bi bi-trash" aria-hidden="true" />
                </button>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ read a passage */

export function ReadPassage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [passage, setPassage] = useState<Passage | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [phase, setPhase] = useState<'ready' | 'recording' | 'submitting'>('ready')
  const [listening, setListening] = useState(false)
  const recorder = useRecorder()
  const stopping = useRef(false)

  useEffect(() => {
    api.passages()
      .then((d) => {
        const p = [...d.passages, ...d.custom].find((x) => x.id === id)
        if (p) setPassage(p)
        else setError('Passage not found.')
      })
      .catch((e) => setError(e.message))
    return () => stopSpeaking()
  }, [id])

  useEffect(() => {
    if (phase === 'recording' && recorder.elapsed >= MAX_SECONDS) finish()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recorder.elapsed, phase])

  async function start() {
    stopSpeaking()
    setListening(false)
    if (await recorder.start()) setPhase('recording')
  }

  async function finish() {
    if (stopping.current || !passage) return
    stopping.current = true
    const seconds = recorder.elapsed
    const blob = await recorder.stop()
    if (seconds < 3) {
      setPhase('ready')
      stopping.current = false
      toast('That was too short. Read the whole passage, then stop.', 'info')
      return
    }
    setPhase('submitting')
    try {
      const result = await api.submitReading(blob, passage.id)
      navigate(`/reading/result/${result.id}`)
    } catch (e) {
      toast((e as Error).message, 'danger')
      setPhase('ready')
    } finally {
      stopping.current = false
    }
  }

  async function listen() {
    if (!passage) return
    if (listening) {
      stopSpeaking()
      setListening(false)
      return
    }
    setListening(true)
    await speak(passage.text)
    setListening(false)
  }

  if (error) return <ErrorState message={error} />
  if (!passage) return <Loading />
  const recording = phase === 'recording'
  return (
    <div className="page">
      <Link to="/reading" className="small text-decoration-none">
        <i className="bi bi-arrow-left me-1" aria-hidden="true" />
        All passages
      </Link>
      <PageTitle title={passage.title} subtitle={`${passage.level_label} · CEFR ${passage.cefr} · ${passage.focus}`} />
      <div className={`reading-text ${recording ? 'live' : ''} ${passage.kind === 'poem' || passage.kind === 'dialogue' ? 'lines' : ''}`}>{passage.text}</div>
      <div className="d-flex flex-wrap align-items-center gap-3 mt-3">
        <button
          className={`orb orb-sm ${recording ? '' : 'idle'}`}
          style={{ transform: `scale(${recording ? 1 + recorder.level * 0.3 : 1})` }}
          onClick={recording ? finish : start}
          disabled={phase === 'submitting' || recorder.state === 'requesting'}
          aria-label={recording ? 'Stop and score my reading' : 'Start reading aloud'}
        >
          <i className={`bi ${recording ? 'bi-stop-fill' : 'bi-mic-fill'}`} aria-hidden="true" />
        </button>
        <div>
          {recording ? (
            <>
              <div className="fw-medium tabular">{clock(recorder.elapsed)}</div>
              <div className="small text-2">Reading… tap stop when you reach the end</div>
            </>
          ) : phase === 'submitting' ? (
            <div className="text-2">Checking every word…</div>
          ) : (
            <div className="text-2">Tap the microphone and read the passage aloud at a natural pace.</div>
          )}
        </div>
        {ttsSupported && phase === 'ready' && (
          <Button variant="link" className="ms-auto text-decoration-none" onClick={listen}>
            <i className={`bi ${listening ? 'bi-stop-circle' : 'bi-volume-up'} me-1`} aria-hidden="true" />
            {listening ? 'Stop model reading' : 'Hear a model reading'}
          </Button>
        )}
      </div>
      {recorder.error && <Alert variant="danger" className="rounded-4 mt-3">{recorder.error}</Alert>}
      <p className="small text-3 mt-3 mb-0">Aim for about {passage.target_wpm} words per minute. Pause at commas and full stops.</p>
    </div>
  )
}

/* ------------------------------------------------------------------ result */

const SCORE_LABELS: [keyof ReadingAttempt['result']['scores'], string, string][] = [
  ['accuracy', 'Accuracy', 'Words read exactly as written'],
  ['pace', 'Pace', 'Correct words per minute against the level target'],
  ['phrasing', 'Phrasing', 'Pauses at punctuation, not inside phrases'],
  ['clarity', 'Clarity', 'Correct words the recogniser heard clearly'],
  ['expression', 'Expression', 'Pitch movement: not flat'],
]

export function ReadingResult() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [a, setA] = useState<ReadingAttempt | null>(null)
  const [error, setError] = useState<string | null>(null)
  const audioRef = useRef<HTMLAudioElement>(null)
  useEffect(() => {
    api.reading(id).then(setA).catch((e) => setError(e.message))
  }, [id])
  const tone = useMemo(() => (a ? (a.result.overall >= 85 ? 'good' : a.result.overall >= 65 ? 'ok' : 'low') : 'ok'), [a])

  if (error) return <ErrorState message={error} />
  if (!a) return <Loading />
  const r = a.result
  const seek = (t: number | null) => {
    if (t == null || !audioRef.current) return
    audioRef.current.currentTime = Math.max(0, t - 0.15)
    audioRef.current.play().catch(() => undefined)
  }
  return (
    <div className="page">
      <Link to="/reading" className="small text-decoration-none">
        <i className="bi bi-arrow-left me-1" aria-hidden="true" />
        All passages
      </Link>
      <PageTitle
        title={a.title}
        subtitle={`${a.passage?.level_label ?? ''} · read ${when(a.created_at)}`}
        actions={
          <>
            <Button variant="dark" className="rounded-pill" onClick={() => navigate(`/reading/${a.passage_id}`)}>
              <i className="bi bi-arrow-repeat me-1" aria-hidden="true" />
              Read again
            </Button>
            <Button
              variant="link"
              className="text-danger"
              aria-label="Delete this reading"
              onClick={async () => {
                await api.deleteReading(a.id)
                toast('Reading deleted')
                navigate('/reading')
              }}
            >
              <i className="bi bi-trash" aria-hidden="true" />
            </Button>
          </>
        }
      />

      <div className="reading-score">
        <div className={`score-ring ${tone}`} style={{ ['--pct' as string]: `${r.overall}%` }}>
          <span className="tabular">{r.overall}</span>
          <small>/ 100</small>
        </div>
        <div className="flex-grow-1">
          <div className="fw-medium mb-2">{r.verdict}</div>
          {SCORE_LABELS.map(([key, label, hint]) => {
            const v = r.scores[key]
            if (v == null) return null
            return (
              <div key={key} className="score-row" title={hint}>
                <span className="small">{label}</span>
                <ProgressBar now={v} style={{ height: 8 }} className="flex-grow-1" />
                <span className="small tabular">{v}</span>
              </div>
            )
          })}
        </div>
      </div>

      <div className="metric-strip my-3">
        <div><strong className="tabular">{Math.round(r.accuracy * 100)}%</strong><span>words correct</span></div>
        <div><strong className="tabular">{Math.round(r.wcpm)}</strong><span>correct words / min (target {r.target_wpm})</span></div>
        <div><strong className="tabular">{r.counts.misread + r.counts.skipped}</strong><span>misread or skipped</span></div>
        <div><strong className="tabular">{r.counts.mid_phrase_pauses}</strong><span>pauses inside phrases</span></div>
      </div>

      <section className="soft-card mb-3">
        <div className="d-flex align-items-center mb-2">
          <h2 className="h6 mb-0">Your reading, word by word</h2>
          <span className="ms-auto small text-3">Click a word to hear yourself</span>
        </div>
        {a.has_audio && <audio ref={audioRef} src={api.readingAudioUrl(a.id)} controls className="w-100 mb-3" preload="metadata" />}
        <p className="reading-marked">
          {r.words.map((w, i) => (
            <span
              key={i}
              className={`rw rw-${w.status}`}
              title={w.status === 'misread' ? `Heard “${w.heard}”` : w.status === 'skipped' ? 'Skipped' : w.status === 'unclear' ? 'Not clear' : undefined}
              onClick={() => seek(w.start)}
            >
              {w.text}
            </span>
          )).reduce<React.ReactNode[]>((acc, el, i) => (i ? [...acc, ' ', el] : [el]), [])}
        </p>
        <div className="d-flex flex-wrap gap-3 small text-2">
          <span><span className="rw rw-correct">word</span> correct</span>
          <span><span className="rw rw-unclear">word</span> not clear</span>
          <span><span className="rw rw-misread">word</span> misread</span>
          <span><span className="rw rw-skipped">word</span> skipped</span>
        </div>
      </section>

      <section className="soft-card">
        <h2 className="h6">How to improve</h2>
        <ul className="tips mb-0">
          {r.suggestions.map((s, i) => (
            <li key={i}>
              <span className="chip me-2 text-capitalize">{s.area}</span>
              {s.tip}
            </li>
          ))}
        </ul>
        {(a.cards_added ?? 0) > 0 && <div className="small text-3 mt-2">Words to practise were added to your Review cards.</div>}
      </section>
    </div>
  )
}
