import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ErrorState, Loading, PageTitle } from '../components/ui'
import { api } from '../lib/api'
import { band, CRITERIA, PART_LABEL, when } from '../lib/format'
import type { SessionReport as Session } from '../lib/types'

export default function SessionReport() {
  const { id = '' } = useParams()
  const [data, setData] = useState<Session | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null)
    api.session(id).then(setData).catch((e) => setError(e.message))
  }, [id])
  useEffect(load, [load])

  if (error) return <div className="page"><ErrorState message={error} onRetry={load} /></div>
  if (!data) return <div className="page"><Loading label="Loading test report" /></div>

  const mids = CRITERIA.map((c) => data.bands[c.key]).filter((v): v is number => v != null)
  const overall = mids.length === 4 ? Math.round((mids.reduce((a, b) => a + b, 0) / 4) * 2) / 2 : null

  return (
    <div className="page">
      <PageTitle title="Mock test report" subtitle={`${when(data.created_at)} · ${data.attempts.length} answers analysed`} actions={<Link to="/mock-test" className="btn btn-dark">Take another test</Link>} />

      <section className="mb-4">
        <div className="text-2 small">Overall estimate across the test</div>
        <div className="font-display gradient-text mb-3" style={{ fontSize: '2.8rem', lineHeight: 1.1 }}>
          {overall != null ? `Band ${overall.toFixed(1)}` : 'Partial'}
        </div>
        <div className="row g-3">
          {CRITERIA.map((c) => (
            <div key={c.key} className="col-6 col-xl-3">
              <div className={`band-card c-${c.key}`}>
                <div className="band-label small d-flex align-items-center gap-2">
                  <i className={`bi ${c.icon}`} aria-hidden="true" /> {c.short}
                </div>
                <div className="band-value mt-2">{band(data.bands[c.key])}</div>
                <div className="small mt-1" style={{ color: 'var(--c-text)' }}>average estimate</div>
              </div>
            </div>
          ))}
        </div>
        <div className="small text-3 mt-2">Estimates from measured features, not official IELTS scores.</div>
      </section>

      <section className="panel">
        <div className="panel-title">Your answers</div>
        {data.attempts.length === 0 ? (
          <div className="text-2">No answers were saved for this test.</div>
        ) : (
          data.attempts.map((a) => (
            <Link key={a.id} to={`/report/${a.id}`} className="list-row">
              <span className="chip">{PART_LABEL[a.part].split(' · ')[0]}</span>
              <span className="flex-grow-1">{a.question_text}</span>
              <span className="small text-2 d-none d-md-inline tabular">{a.word_count} words</span>
              <i className="bi bi-chevron-right text-3" aria-hidden="true" />
            </Link>
          ))
        )}
      </section>
    </div>
  )
}
