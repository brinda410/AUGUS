import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { EmptyState, ErrorState, Loading, PageTitle } from '../components/ui'
import { api } from '../lib/api'
import { CRITERIA, CRITERION_FILL, errorLabel, shortDate } from '../lib/format'
import type { Progress as ProgressData } from '../lib/types'

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="soft-card h-100">
      <div className="font-display tabular" style={{ fontSize: '1.9rem' }}>{value}</div>
      <div className="small text-2">{label}</div>
    </div>
  )
}

export default function Progress() {
  const [data, setData] = useState<ProgressData | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null)
    api.progress().then(setData).catch((e) => setError(e.message))
  }, [])
  useEffect(load, [load])

  if (error) return <div className="page"><ErrorState message={error} onRetry={load} /></div>
  if (!data) return <div className="page"><Loading label="Loading progress" /></div>

  if (data.totals.answers === 0) {
    return (
      <div className="page">
        <PageTitle title="Progress" />
        <EmptyState
          icon="bi-graph-up-arrow"
          title="Your progress starts with one answer"
          body="Each answer adds a point to your charts: band estimates per criterion, speaking speed, fillers and the grammar patterns you repeat most."
          action={<Link to="/practice/2" className="btn btn-dark">Answer a cue card</Link>}
        />
      </div>
    )
  }

  const series = data.series.map((s, i) => ({ ...s, label: `${i + 1} · ${shortDate(s.created_at)}` }))
  const maxError = Math.max(1, ...data.recurring_errors.map((e) => e.count))
  const passRate = data.totals.retries ? `${Math.round((data.totals.retries_passed / data.totals.retries) * 100)}%` : '–'

  return (
    <div className="page">
      <PageTitle title="Progress" subtitle="Estimates per answer, from your own recordings." />

      <div className="row g-3 mb-4">
        <div className="col-6 col-lg-3"><Stat value={`${data.totals.answers}`} label="answers" /></div>
        <div className="col-6 col-lg-3"><Stat value={`${data.totals.minutes_spoken}`} label="minutes spoken" /></div>
        <div className="col-6 col-lg-3"><Stat value={`${data.totals.streak_days}`} label="day streak" /></div>
        <div className="col-6 col-lg-3"><Stat value={passRate} label="say-it-again fixes passed" /></div>
      </div>

      <section className="panel mb-4">
        <div className="panel-title">Band estimates by criterion</div>
        <div style={{ height: 300 }}>
          <ResponsiveContainer>
            <LineChart data={series} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid stroke="#E3E6EB" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#5F6368' }} tickLine={false} axisLine={false} minTickGap={24} />
              <YAxis domain={[3, 9]} ticks={[3, 4, 5, 6, 7, 8, 9]} tick={{ fontSize: 12, fill: '#5F6368' }} tickLine={false} axisLine={false} />
              <Tooltip contentStyle={{ borderRadius: 12, border: '1px solid #E3E6EB' }} />
              <Legend iconType="circle" wrapperStyle={{ fontSize: 13 }} />
              {CRITERIA.map((c) => (
                <Line key={c.key} type="monotone" dataKey={c.key} name={c.short} stroke={CRITERION_FILL[c.key]} strokeWidth={2.2} dot={{ r: 3 }} connectNulls />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>

      <div className="row g-3">
        <div className="col-lg-7">
          <section className="panel h-100">
            <div className="panel-title">Delivery over time</div>
            <div style={{ height: 240 }}>
              <ResponsiveContainer>
                <LineChart data={series} margin={{ top: 8, right: 4, left: -16, bottom: 0 }}>
                  <CartesianGrid stroke="#E3E6EB" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#5F6368' }} tickLine={false} axisLine={false} minTickGap={24} />
                  <YAxis yAxisId="wpm" tick={{ fontSize: 12, fill: '#5F6368' }} tickLine={false} axisLine={false} />
                  <YAxis yAxisId="fill" orientation="right" tick={{ fontSize: 12, fill: '#5F6368' }} tickLine={false} axisLine={false} />
                  <Tooltip contentStyle={{ borderRadius: 12, border: '1px solid #E3E6EB' }} />
                  <Legend iconType="circle" wrapperStyle={{ fontSize: 13 }} />
                  <Line yAxisId="wpm" type="monotone" dataKey="speech_rate_wpm" name="Words per minute" stroke="#2F5BEA" strokeWidth={2.2} dot={{ r: 3 }} />
                  <Line yAxisId="fill" type="monotone" dataKey="fillers_per_min" name="Fillers per minute" stroke="#F59E0B" strokeWidth={2.2} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>
        <div className="col-lg-5">
          <section className="panel h-100 c-grammar">
            <div className="panel-title">Grammar patterns you repeat</div>
            {data.recurring_errors.length === 0 ? (
              <div className="text-2 small">Patterns appear once the language check has reviewed some answers.</div>
            ) : (
              <>
                <div className="small text-2 mb-3">From your last {data.recurring_window} answers.</div>
                {data.recurring_errors.map((e) => (
                  <div key={e.error_type} className="mb-3">
                    <div className="d-flex justify-content-between small mb-1">
                      <span>{errorLabel(e.error_type)}</span>
                      <span className="text-2 tabular">{e.count}</span>
                    </div>
                    <div className="range-track" style={{ background: 'var(--c-tint)' }}>
                      <div className="range-fill" style={{ left: 0, width: `${(e.count / maxError) * 100}%` }} />
                    </div>
                  </div>
                ))}
              </>
            )}
          </section>
        </div>
      </div>
    </div>
  )
}
