import { useEffect, useState } from 'react'
import { Button } from 'react-bootstrap'
import { Link } from 'react-router-dom'
import { EmptyState, ErrorState, Loading, PageTitle, useToast } from '../components/ui'
import { api } from '../lib/api'
import { errorLabel } from '../lib/format'
import { speak, ttsSupported } from '../lib/tts'
import type { ReviewDue } from '../lib/types'

const GRADES: { rating: 1 | 2 | 3 | 4; label: string; hint: string }[] = [
  { rating: 1, label: 'Again', hint: 'I got it wrong' },
  { rating: 2, label: 'Hard', hint: 'Right, with effort' },
  { rating: 3, label: 'Good', hint: 'Right' },
  { rating: 4, label: 'Easy', hint: 'Instant' },
]

const KIND = {
  grammar: { icon: 'bi-diagram-3', c: 'grammar', prompt: 'You said:', task: 'Say the corrected sentence aloud, then reveal.' },
  vocabulary: { icon: 'bi-book', c: 'lexical', prompt: 'You said:', task: 'Say a better word or phrase, then reveal.' },
  pronunciation: { icon: 'bi-soundwave', c: 'pronunciation', prompt: 'Say this word clearly:', task: 'Say it slowly, then at normal speed, then reveal.' },
}

export default function Review() {
  const toast = useToast()
  const [data, setData] = useState<ReviewDue | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [index, setIndex] = useState(0)
  const [revealed, setRevealed] = useState(false)
  const [done, setDone] = useState(0)

  const load = () => {
    setError(null)
    api.reviewDue().then((d) => {
      setData(d)
      setIndex(0)
      setRevealed(false)
    }).catch((e) => setError(e.message))
  }
  useEffect(load, [])

  if (error) return <div className="page"><ErrorState message={error} onRetry={load} /></div>
  if (!data) return <div className="page"><Loading label="Loading your cards" /></div>

  const card = data.cards[index]
  const grade = async (rating: 1 | 2 | 3 | 4) => {
    try {
      await api.gradeCard(card.id, rating)
      setDone((d) => d + 1)
      setRevealed(false)
      setIndex((i) => i + 1)
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Could not save', 'danger')
    }
  }

  return (
    <div className="page" style={{ maxWidth: 760 }}>
      <PageTitle title="Review" subtitle={`${data.total_cards} card(s) made from your own answers · scheduled with FSRS`} />
      {!card ? (
        <EmptyState
          icon="bi-check2-circle"
          title={done ? `Done: ${done} card(s) reviewed` : 'Nothing due right now'}
          body="Cards come back just before you are likely to forget them. New cards are added after each answer."
          action={<Link to="/coach" className="btn btn-dark">Back to today’s plan</Link>}
        />
      ) : (
        <div className={`review-card c-${KIND[card.kind].c}`}>
          <div className="d-flex justify-content-between small text-2 mb-3">
            <span className="chip chip-c"><i className={`bi ${KIND[card.kind].icon}`} aria-hidden="true" /> {card.kind === 'grammar' ? errorLabel(card.skill) : card.kind}</span>
            <span className="tabular">{index + 1} / {data.cards.length}</span>
          </div>
          <div className="small text-2">{KIND[card.kind].prompt}</div>
          <div className="fs-4 font-display my-2">
            {card.front}
            {card.kind === 'pronunciation' && ttsSupported && (
              <button className="icon-btn ms-2" style={{ width: 36, height: 36 }} onClick={() => speak(card.front)} aria-label="Hear the word">
                <i className="bi bi-volume-up" aria-hidden="true" />
              </button>
            )}
          </div>
          {!revealed ? (
            <>
              <p className="small text-2">{KIND[card.kind].task}</p>
              <Button variant="dark" onClick={() => setRevealed(true)}>Show answer</Button>
            </>
          ) : (
            <>
              <div className="soft-card my-3">
                <div className="fw-medium">{card.back}</div>
                {card.note && <div className="small text-2 mt-1">{card.note}</div>}
              </div>
              <div className="small text-2 mb-2">How well did you remember it?</div>
              <div className="d-flex flex-wrap gap-2">
                {GRADES.map((g) => (
                  <Button key={g.rating} variant={g.rating === 3 ? 'dark' : 'outline-dark'} onClick={() => grade(g.rating)} title={g.hint}>
                    {g.label}
                  </Button>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
