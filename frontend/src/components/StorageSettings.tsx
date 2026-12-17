import { useCallback, useEffect, useState } from 'react'
import { Button, Form } from 'react-bootstrap'
import { api } from '../lib/api'
import type { DeleteRecordings, StorageUsage } from '../lib/types'
import { ConfirmModal, useToast } from './ui'

const mb = (bytes: number) => (bytes < 1e6 ? `${Math.round(bytes / 1e3)} KB` : `${(bytes / 1e6).toFixed(1)} MB`)

type Pending = { title: string; body: string; label: string; request: DeleteRecordings }

/** How much recording storage is used, and bulk deletion: audio only (scores kept) or everything. */
export function StorageSettings() {
  const [usage, setUsage] = useState<StorageUsage | null>(null)
  const [days, setDays] = useState(30)
  const [pending, setPending] = useState<Pending | null>(null)
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  const load = useCallback(() => {
    api.storage().then(setUsage).catch(() => setUsage(null))
  }, [])
  useEffect(load, [load])

  async function run() {
    if (!pending) return
    setBusy(true)
    try {
      const out = await api.deleteRecordings(pending.request)
      toast(`Deleted ${out.speaking + out.reading} item${out.speaking + out.reading === 1 ? '' : 's'}, freed ${mb(out.bytes_freed)}`)
      setPending(null)
      load()
    } catch (e) {
      toast((e as Error).message, 'danger')
    } finally {
      setBusy(false)
    }
  }

  const audioCount = usage ? usage.speaking.with_audio + usage.reading.with_audio : 0
  return (
    <section className="panel mb-4" id="storage">
      <div className="panel-title">Recordings and storage</div>
      {usage && (
        <div className="metric-strip mb-3">
          <div><strong className="tabular">{mb(usage.total_bytes)}</strong><span>audio stored</span></div>
          <div><strong className="tabular">{usage.speaking.with_audio}/{usage.speaking.count}</strong><span>speaking answers with audio</span></div>
          <div><strong className="tabular">{usage.reading.with_audio}/{usage.reading.count}</strong><span>readings with audio</span></div>
        </div>
      )}
      <p className="small text-2">
        Deleting <strong>audio only</strong> keeps every transcript, score and your progress; you just can’t replay those recordings.
      </p>
      <div className="d-flex flex-wrap gap-2 align-items-center mb-2">
        <Form.Select size="sm" value={days} onChange={(e) => setDays(Number(e.target.value))} style={{ width: 'auto' }} aria-label="Age of recordings">
          <option value={7}>older than 7 days</option>
          <option value={30}>older than 30 days</option>
          <option value={90}>older than 90 days</option>
        </Form.Select>
        <Button
          size="sm"
          variant="outline-dark"
          disabled={!audioCount}
          onClick={() => setPending({
            title: `Delete audio older than ${days} days?`,
            body: 'The recordings are deleted for good. Transcripts, scores and progress stay.',
            label: 'Delete old audio',
            request: { kind: 'all', mode: 'audio', older_than_days: days },
          })}
        >
          <i className="bi bi-clock-history me-1" aria-hidden="true" />Delete old audio
        </Button>
        <Button
          size="sm"
          variant="outline-dark"
          disabled={!audioCount}
          onClick={() => setPending({
            title: 'Delete all audio?',
            body: `All ${audioCount} recordings are deleted for good. Transcripts, scores and progress stay.`,
            label: 'Delete all audio',
            request: { kind: 'all', mode: 'audio' },
          })}
        >
          <i className="bi bi-mic-mute me-1" aria-hidden="true" />Delete all audio, keep scores
        </Button>
        <Button
          size="sm"
          variant="outline-danger"
          disabled={!usage?.reading.count}
          onClick={() => setPending({
            title: 'Delete all readings?',
            body: 'Every read-aloud recording and its score is deleted for good. Speaking answers stay.',
            label: 'Delete readings',
            request: { kind: 'reading', mode: 'everything' },
          })}
        >
          <i className="bi bi-book me-1" aria-hidden="true" />Delete all readings
        </Button>
      </div>
      <ConfirmModal
        show={!!pending}
        title={pending?.title ?? ''}
        body={pending?.body ?? ''}
        confirmLabel={pending?.label ?? 'Delete'}
        busy={busy}
        onConfirm={run}
        onHide={() => setPending(null)}
      />
    </section>
  )
}
