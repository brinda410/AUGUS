import { useCallback, useEffect, useRef, useState } from 'react'
import { Button, Form } from 'react-bootstrap'
import { Link, useSearchParams } from 'react-router-dom'
import { PageTitle, useToast } from '../components/ui'
import { api } from '../lib/api'
import { britishVoiceAvailable, speak, ttsSupported } from '../lib/tts'
import type { DictionaryEntry, WordEntry } from '../lib/types'

const RECENT_KEY = 'augus.recentLookups'
const STARTERS = ['schedule', 'water', 'either', 'tomato', 'vitamin', 'aluminium', 'often', 'privacy', 'garage', 'advertisement']

function recentLookups(): string[] {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]')
  } catch {
    return []
  }
}

/** Play the dictionary's British recording; fall back to a British synthetic voice. */
export function SayBritish({ word, recording, size = 'md' }: { word: string; recording?: string | null; size?: 'sm' | 'md' }) {
  const audio = useRef<HTMLAudioElement | null>(null)
  const sm = size === 'sm'
  const playRecording = () => {
    audio.current?.pause()
    if (!recording) return
    audio.current = new Audio(recording)
    audio.current.play().catch(() => speak(word))
  }
  return (
    <div className="d-inline-flex gap-1 align-items-center">
      {recording && (
        <Button size="sm" variant="dark" className="rounded-pill" onClick={playRecording} aria-label={`Play a British recording of ${word}`}>
          <i className="bi bi-play-fill" aria-hidden="true" /> {!sm && 'UK recording'}
        </Button>
      )}
      {ttsSupported && (
        <>
          <Button size="sm" variant="outline-dark" className="rounded-pill" onClick={() => speak(word)} aria-label={`Say ${word} in a British voice`}>
            <i className="bi bi-volume-up" aria-hidden="true" /> {!sm && 'British voice'}
          </Button>
          <Button size="sm" variant="outline-secondary" className="rounded-pill" onClick={() => speak(word, { rate: 0.6 })} aria-label={`Say ${word} slowly`}>
            <i className="bi bi-hourglass-split" aria-hidden="true" /> {!sm && 'Slowly'}
          </Button>
        </>
      )}
    </div>
  )
}

export default function Dictionary() {
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(params.get('q') ?? '')
  const [entry, setEntry] = useState<DictionaryEntry | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [recent, setRecent] = useState<string[]>(recentLookups)
  const [mine, setMine] = useState<WordEntry[]>([])
  const toast = useToast()

  const search = useCallback(async (term: string) => {
    const word = term.trim().toLowerCase()
    if (!word) return
    setBusy(true)
    setError(null)
    setParams({ q: word }, { replace: true })
    try {
      const found = await api.lookup(word)
      setEntry(found)
      setRecent((r) => {
        const next = [found.word, ...r.filter((x) => x !== found.word)].slice(0, 12)
        localStorage.setItem(RECENT_KEY, JSON.stringify(next))
        return next
      })
    } catch (err) {
      setEntry(null)
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }, [setParams])

  useEffect(() => {
    api.learntWords().then(setMine).catch(() => setMine([]))
    const initial = params.get('q')
    if (initial) search(initial)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function add() {
    if (!entry) return
    try {
      await api.addWord(entry.word)
      setEntry({ ...entry, on_my_list: true, status: 'new' })
      toast(`“${entry.word}” added to today’s words`)
    } catch (err) {
      toast((err as Error).message, 'danger')
    }
  }

  const pick = (w: string) => {
    setQ(w)
    search(w)
  }

  return (
    <div className="page" style={{ maxWidth: 900 }}>
      <PageTitle
        title="Dictionary"
        subtitle="Any English word with its British pronunciation (Received Pronunciation IPA, a UK recording where one exists, and a British voice), meanings and examples."
      />
      {ttsSupported && !britishVoiceAvailable() && (
        <div className="small text-warning mb-2">
          <i className="bi bi-exclamation-triangle me-1" aria-hidden="true" />
          This browser has no British voice installed, so the synthetic voice may sound American. UK recordings still play.
        </div>
      )}
      <Form
        onSubmit={(e) => {
          e.preventDefault()
          search(q)
        }}
        className="d-flex gap-2 mb-3"
      >
        <Form.Control size="lg" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type any English word" maxLength={40} aria-label="Word to look up" autoFocus />
        <Button type="submit" variant="dark" size="lg" disabled={busy}>
          {busy ? <span className="spinner-border spinner-border-sm" /> : 'Look up'}
        </Button>
      </Form>

      {error && <div className="text-danger mb-3">{error}</div>}

      {entry && (
        <article className="dict-entry mb-4">
          <div className="d-flex align-items-baseline flex-wrap gap-3 mb-2">
            <h2 className="display-6 font-display mb-0">{entry.word}</h2>
            {entry.ipa_uk && <span className="ipa" title="British (Received Pronunciation)">UK {entry.ipa_uk}</span>}
            {entry.level && entry.level !== 'other' && <span className="chip">{entry.level}</span>}
          </div>
          <div className="d-flex flex-wrap gap-2 align-items-center mb-3">
            <SayBritish word={entry.word} recording={entry.audio_uk} />
            {entry.on_my_list ? (
              <Link to="/words" className="btn btn-sm btn-outline-success rounded-pill">
                <i className="bi bi-check2 me-1" aria-hidden="true" />{entry.status === 'learnt' ? 'Learnt' : 'On my list'}
              </Link>
            ) : (
              <Button size="sm" variant="outline-primary" className="rounded-pill" onClick={add}>
                <i className="bi bi-plus-lg me-1" aria-hidden="true" />Add to my words
              </Button>
            )}
          </div>
          {entry.definition && <p className="lead mb-2">{entry.definition}</p>}
          {!!entry.collocations?.length && (
            <div className="d-flex flex-wrap gap-1 mb-2">
              {entry.collocations.map((c) => <span key={c} className="chip chip-soft">{c}</span>)}
            </div>
          )}
          {!!entry.examples?.length && (
            <ul className="examples mb-3">
              {entry.examples.map((ex) => (
                <li key={ex}>
                  {ex}{' '}
                  <button className="link-btn" onClick={() => speak(ex)} aria-label="Hear this sentence in a British voice">
                    <i className="bi bi-volume-up" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {!!entry.meanings?.length && (
            <div className="meanings">
              {entry.meanings.map((m, i) => (
                <div key={i} className="meaning">
                  <span className="pos">{m.pos}</span>
                  <div>
                    <div>{m.definition}</div>
                    {m.example && (
                      <div className="small text-2 fst-italic">
                        “{m.example}”{' '}
                        <button className="link-btn" onClick={() => speak(m.example!)} aria-label="Hear this example">
                          <i className="bi bi-volume-up" aria-hidden="true" />
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
          <div className="small text-3 mt-2">
            Meanings and recordings from the Free Dictionary API (Wiktionary){entry.source === 'augus' ? '; definition, collocations and examples from AUGUS' : ''}.
          </div>
        </article>
      )}

      <div className="row g-3">
        <div className="col-md-6">
          <section className="soft-card h-100">
            <h3 className="h6">Words people say the American way</h3>
            <p className="small text-2 mb-2">Hear the British pronunciation of words that differ most between accents.</p>
            <div className="d-flex flex-wrap gap-1">
              {STARTERS.map((w) => <button key={w} className="chip chip-soft border-0" onClick={() => pick(w)}>{w}</button>)}
            </div>
          </section>
        </div>
        <div className="col-md-6">
          <section className="soft-card h-100">
            <h3 className="h6">Recent and learnt</h3>
            {recent.length + mine.length === 0 ? (
              <p className="small text-3 mb-0">Words you look up and learn appear here.</p>
            ) : (
              <div className="d-flex flex-wrap gap-1">
                {[...new Set([...recent, ...mine.map((m) => m.word)])].slice(0, 30).map((w) => (
                  <button key={w} className="chip chip-soft border-0" onClick={() => pick(w)}>{w}</button>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}
