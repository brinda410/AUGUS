import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Form } from 'react-bootstrap'
import { ConfirmModal, EmptyState, ErrorState, Loading, PageTitle, useToast } from '../components/ui'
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
  const [selecting, setSelecting] = useState(false)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const toast = useToast()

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

  const toggle = (id: string) =>
    setSelected((s) => {
      const next = new Set(s)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  async function removeSelected() {
    setBusy(true)
    try {
      await api.deleteRecordings({ kind: 'speaking', mode: 'everything', ids: [...selected] })
      setItems((list) => list?.filter((a) => !selected.has(a.id)) ?? null)
      toast(`Deleted ${selected.size} answer${selected.size === 1 ? '' : 's'}`)
      setSelected(new Set())
      setSelecting(false)
      setConfirm(false)
    } catch (e) {
      toast((e as Error).message, 'danger')
    } finally {
      setBusy(false)
    }
  }

  const groups = new Map<string, AttemptSummary[]>()
  for (const a of items) {
    const key = dayLabel(a.created_at)
    groups.set(key, [...(groups.get(key) ?? []), a])
  }

  return (
    <div className="page">
      <div className="d-flex align-items-start gap-2 flex-wrap">
        <PageTitle title="History" subtitle={`${items.length} answers`} />
        <div className="ms-auto d-flex gap-2 align-items-center history-actions">
          {selecting ? (
            <>
              <Button size="sm" variant="outline-secondary" className="rounded-pill" onClick={() => setSelected(new Set(items.map((a) => a.id)))}>Select all</Button>
              <Button size="sm" variant="danger" className="rounded-pill" disabled={!selected.size} onClick={() => setConfirm(true)}>
                <i className="bi bi-trash me-1" aria-hidden="true" />Delete {selected.size || ''}
              </Button>
              <Button size="sm" variant="link" onClick={() => { setSelecting(false); setSelected(new Set()) }}>Cancel</Button>
            </>
          ) : (
            <>
              <Link to="/settings#storage" className="small">Storage</Link>
              <Button size="sm" variant="outline-dark" className="rounded-pill" onClick={() => setSelecting(true)}>
                <i className="bi bi-check2-square me-1" aria-hidden="true" />Select
              </Button>
            </>
          )}
        </div>
      </div>
      {[...groups.entries()].map(([day, list]) => (
        <section key={day} className="mb-4">
          <h2 className="h6 text-2 fw-medium mb-2">{day}</h2>
          <div className="panel py-1">
            {list.map((a) => (
              <Link
                key={a.id}
                to={`/report/${a.id}`}
                className={`list-row ${selected.has(a.id) ? 'selected' : ''}`}
                onClick={(e) => {
                  if (!selecting) return
                  e.preventDefault()
                  toggle(a.id)
                }}
              >
                {selecting && <Form.Check readOnly checked={selected.has(a.id)} aria-label="Select answer" className="m-0" />}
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
      <ConfirmModal
        show={confirm}
        title={`Delete ${selected.size} answer${selected.size === 1 ? '' : 's'}?`}
        body="The recordings, transcripts and reports are deleted for good. This can’t be undone."
        confirmLabel="Delete"
        busy={busy}
        onConfirm={removeSelected}
        onHide={() => setConfirm(false)}
      />
    </div>
  )
}
