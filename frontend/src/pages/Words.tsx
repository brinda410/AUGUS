import { useEffect, useState } from 'react'
import { Button, Form, ProgressBar } from 'react-bootstrap'
import { ErrorState, Loading, PageTitle, useToast } from '../components/ui'
import { api } from '../lib/api'
import { speak, ttsSupported } from '../lib/tts'
import type { DictionaryEntry, SentenceCheck, WordEntry, WordsToday } from '../lib/types'

function Speak({ text }: { text: string }) {
  if (!ttsSupported) return null
  return (
    <button className="icon-btn" style={{ width: 34, height: 34, fontSize: '1rem' }} onClick={() => speak(text)} aria-label={`Hear “${text}”`}>
      <i className="bi bi-volume-up" aria-hidden="true" />
    </button>
  )
}

function WordCard({ entry, onLearnt }: { entry: WordEntry; onLearnt: (w: WordEntry, stats: WordsToday['stats']) => void }) {
  const [sentence, setSentence] = useState(entry.sentence)
  const [check, setCheck] = useState<SentenceCheck | null>(null)
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  const learnt = entry.status === 'learnt'

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!sentence.trim()) return
    setBusy(true)
    try {
      const res = await api.practiseWord(entry.word, sentence)
      setCheck(res.check)
      if (res.check.ok) onLearnt(res.word, res.stats)
    } catch (err) {
      toast((err as Error).message, 'danger')
    } finally {
      setBusy(false)
    }
  }

  return (
    <article className={`word-card ${learnt ? 'learnt' : ''}`}>
      <header className="d-flex align-items-center gap-2">
        <h3 className="h5 mb-0 font-display">{entry.word}</h3>
        <Speak text={entry.word} />
        <span className="small text-3">{entry.pos}</span>
        <span className="chip ms-auto">{entry.level}</span>
        {learnt && <i className="bi bi-check-circle-fill text-success" aria-label="Learnt" />}
      </header>
      <p className="mb-2">{entry.definition}</p>
      <div className="d-flex flex-wrap gap-1 mb-2">
        {entry.collocations.map((c) => (
          <span key={c} className="chip chip-soft">{c}</span>
        ))}
      </div>
      <ul className="examples">
        {entry.examples.map((ex) => (
          <li key={ex}>
            {ex} <Speak text={ex} />
          </li>
        ))}
      </ul>
      <Form onSubmit={submit}>
        <Form.Label className="small fw-medium">{learnt ? 'Your sentence' : 'Now use it in a sentence about your own life'}</Form.Label>
        <div className="d-flex gap-2">
          <Form.Control
            value={sentence}
            onChange={(e) => setSentence(e.target.value)}
            placeholder={`e.g. something true for you with “${entry.word}”`}
            maxLength={400}
            aria-label={`Your sentence using ${entry.word}`}
          />
          <Button type="submit" variant={learnt ? 'outline-secondary' : 'dark'} disabled={busy || !sentence.trim()}>
            Check
          </Button>
        </div>
      </Form>
      {check && (
        <div className={`small mt-2 ${check.ok ? 'text-success' : 'text-danger'}`} role="status">
          {check.ok ? <><i className="bi bi-stars me-1" aria-hidden="true" />{check.praise} Word learnt.</> : check.problems.map((p) => <div key={p}>{p}</div>)}
        </div>
      )}
    </article>
  )
}

function Dictionary() {
  const [q, setQ] = useState('')
  const [entry, setEntry] = useState<DictionaryEntry | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  async function search(e: React.FormEvent) {
    e.preventDefault()
    if (!q.trim()) return
    setBusy(true)
    setError(null)
    try {
      setEntry(await api.lookup(q.trim()))
    } catch (err) {
      setEntry(null)
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="soft-card mb-4">
      <h2 className="h6"><i className="bi bi-search me-2" aria-hidden="true" />Dictionary</h2>
      <Form onSubmit={search} className="d-flex gap-2">
        <Form.Control value={q} onChange={(e) => setQ(e.target.value)} placeholder="Look up any English word" maxLength={40} aria-label="Word to look up" />
        <Button type="submit" variant="dark" disabled={busy}>Look up</Button>
      </Form>
      {error && <div className="small text-danger mt-2">{error}</div>}
      {entry && (
        <div className="mt-3">
          <div className="d-flex align-items-center gap-2">
            <strong className="h5 mb-0 font-display">{entry.word}</strong>
            <Speak text={entry.word} />
            {entry.phonetic && <span className="text-3">{entry.phonetic}</span>}
          </div>
          {entry.definition && <p className="mb-1">{entry.definition}</p>}
          {entry.examples?.map((ex) => <div key={ex} className="small text-2">“{ex}”</div>)}
          {entry.meanings?.map((m, i) => (
            <div key={i} className="mb-1">
              <span className="small text-3 me-2">{m.pos}</span>
              {m.definition}
              {m.example && <div className="small text-2">“{m.example}”</div>}
            </div>
          ))}
          <div className="small text-3 mt-1">Source: {entry.source === 'augus' ? 'AUGUS word bank' : 'Free Dictionary API'}</div>
        </div>
      )}
    </section>
  )
}

export default function Words() {
  const [data, setData] = useState<WordsToday | null>(null)
  const [learnt, setLearnt] = useState<WordEntry[]>([])
  const [error, setError] = useState<string | null>(null)
  const toast = useToast()
  const load = () => {
    setError(null)
    Promise.all([api.wordsToday(), api.learntWords()])
      .then(([d, l]) => {
        setData(d)
        setLearnt(l)
      })
      .catch((e) => setError(e.message))
  }
  useEffect(load, [])
  if (error) return <ErrorState message={error} onRetry={load} />
  if (!data) return <Loading />
  const s = data.stats
  const doneToday = data.words.filter((w) => w.status === 'learnt').length
  const maxDay = Math.max(1, ...s.last_7_days.map((d) => d.learnt))

  return (
    <div className="page">
      <PageTitle title="Daily words" subtitle="Five useful IELTS words a day. Learn each one by using it in a sentence of your own; learnt words come back in Review." />

      <div className="metric-strip mb-3">
        <div><strong className="tabular">{s.learnt}</strong><span>words learnt</span></div>
        <div><strong className="tabular">{doneToday}/{data.words.length}</strong><span>today</span></div>
        <div><strong className="tabular">{s.streak_days}</strong><span>day streak</span></div>
        <div className="flex-grow-1" style={{ minWidth: 180 }}>
          <div className="week-bars" aria-label="Words learnt in the last 7 days">
            {s.last_7_days.map((d) => (
              <span key={d.date} title={`${d.date}: ${d.learnt}`} style={{ height: `${10 + (90 * d.learnt) / maxDay}%`, opacity: d.learnt ? 1 : 0.25 }} />
            ))}
          </div>
          <span>last 7 days</span>
        </div>
      </div>
      <ProgressBar now={(100 * s.learnt) / s.bank_size} className="mb-1" style={{ height: 6 }} />
      <div className="small text-3 mb-4">{s.learnt} of {s.bank_size} words in the AUGUS word bank</div>

      <div className="word-grid mb-3">
        {data.words.map((w) => (
          <WordCard
            key={w.word}
            entry={w}
            onLearnt={(word, stats) => {
              setData((d) => (d ? { ...d, stats, words: d.words.map((x) => (x.word === word.word ? word : x)) } : d))
              setLearnt((l) => (l.some((x) => x.word === word.word) ? l : [word, ...l]))
            }}
          />
        ))}
      </div>
      {doneToday === data.words.length && data.more_available && (
        <div className="text-center mb-4">
          <Button
            variant="outline-dark"
            className="rounded-pill"
            onClick={() => api.moreWords().then(setData).catch((e) => toast(e.message, 'danger'))}
          >
            <i className="bi bi-plus-lg me-1" aria-hidden="true" />
            Five more words
          </Button>
        </div>
      )}

      <Dictionary />

      {learnt.length > 0 && (
        <section>
          <h2 className="h5">My words ({learnt.length})</h2>
          <div className="soft-card p-2">
            {learnt.map((w) => (
              <div key={w.word} className="list-row align-items-start">
                <strong className="flex-shrink-0" style={{ minWidth: 140 }}>{w.word}</strong>
                <span className="small text-2 flex-grow-1">{w.sentence}</span>
                <span className="chip">{w.level}</span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
