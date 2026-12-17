import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState, ErrorState, Loading, PageTitle } from '../components/ui'
import { api } from '../lib/api'
import { band, clock, PART_LABEL } from '../lib/format'
import type { AttemptSummary } from '../lib/types'

function dayLabel(iso: string) {
  const d = new Date(iso)
  const today = new Date()
  const yesterday = new Date()
  yesterday.setDate(today.getDate() - 1)
  if (d.toDateString() === today.toDateString()) return 'Today'
  if (d.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })
}

export default function History() {
  const [items, setItems] = useState<AttemptSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null)
    api.attempts(500).then(setItems).catch((e) => setError(e.message))
  }, [])
  useEffect(load, [load])

  if (error) return <div className="page"><ErrorState message={error} onRetry={load} /></div>
  if (!items) return <div className="page"><Loading label="Loading history" /></div>

  if (items.length === 0) {
    return (
      <div className="page">
        <PageTitle title="History" />
        <EmptyState icon="bi-clock-history" title="No answers yet" body="Every answer you record is saved here with its recording, transcript and report." action={<Link to="/practice/1" className="btn btn-dark">Start with Part 1</Link>} />
      </div>
    )
  }

  const groups = new Map<string, AttemptSummary[]>()
  for (const a of items) {
    const key = dayLabel(a.created_at)
    groups.set(key, [...(groups.get(key) ?? []), a])
  }

  return (
    <div className="page">
      <PageTitle title="History" subtitle={`${items.length} answers`} />
      {[...groups.entries()].map(([day, list]) => (
        <section key={day} className="mb-4">
          <h2 className="h6 text-2 fw-medium mb-2">{day}</h2>
          <div className="panel py-1">
            {list.map((a) => (
              <Link key={a.id} to={`/report/${a.id}`} className="list-row">
                <span className="chip">{PART_LABEL[a.part].split(' · ')[0]}</span>
                <span className="flex-grow-1 text-truncate">{a.question_text}</span>
                <span className="small text-2 d-none d-md-inline tabular">{clock(a.duration_s)}</span>
                <span className="chip d-none d-sm-inline-flex tabular">Band {band(a.bands.overall)}</span>
                <i className="bi bi-chevron-right text-3" aria-hidden="true" />
              </Link>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
