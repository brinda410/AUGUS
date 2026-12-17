import { Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { band } from '../lib/format'
import type { Attempt } from '../lib/types'
import { Metric } from './report'

const LINK_LABELS: Record<string, string> = {
  sequencing: 'Sequencing',
  contrast: 'Contrast',
  cause_effect: 'Cause and effect',
  example: 'Examples',
  addition: 'Adding ideas',
  opinion: 'Opinion',
  conclusion: 'Concluding',
  clarifying: 'Clarifying',
}

const COMPLEX_LABELS: Record<string, string> = {
  conditional: 'a conditional (“If I had…, I would…”)',
  relative_clause: 'a relative clause (“a friend who…”)',
  passive: 'the passive (“it was built…”)',
  present_perfect: 'the present perfect (“I’ve always…”)',
  subordinate_clause: 'a subordinate clause (“although…”, “while…”)',
}

export function PronunciationPanel({ attempt }: { attempt: Attempt }) {
  const m = attempt.metrics
  const contour = (m.pitch_contour ?? []).filter((p) => p.st !== null)
  const heat = m.word_clarity ?? []
  const counts = { good: 0, check: 0, unclear: 0 }
  heat.forEach((h) => counts[h.level]++)
  return (
    <section className="panel h-100 c-pronunciation">
      <div className="panel-title">
        <span className="chip chip-c"><i className="bi bi-soundwave" aria-hidden="true" /> Pronunciation</span>
        <span className="ms-auto small text-2 fw-normal">band {band(attempt.bands.pronunciation?.mid)}</span>
      </div>
      <div className="row g-3 mb-3">
        <div className="col-4">
          <Metric
            value={m.pronunciation_score != null ? `${m.pronunciation_score.toFixed(1)}/10` : `${Math.round(m.mean_word_confidence * 100)}%`}
            label={m.pronunciation_score != null ? 'model score' : 'clarity (proxy)'}
            hint={m.pronunciation_score != null ? 'Predicted expert accuracy score, from a model trained on speechocean762' : 'Average recognition confidence'}
          />
        </div>
        <div className="col-4"><Metric value={m.pitch_variation_st != null ? `${m.pitch_variation_st.toFixed(1)} st` : '–'} label="pitch variation" hint="Standard deviation of pitch in semitones. Below 2 sounds flat." /></div>
        <div className="col-4"><Metric value={m.pitch_range_st != null ? `${m.pitch_range_st.toFixed(1)} st` : '–'} label="pitch range" hint="10th–90th percentile span in semitones" /></div>
      </div>
      {contour.length > 5 && (
        <>
          <div className="small text-2 mb-1">
            Intonation {m.monotone ? <span className="chip chip-c ms-1">sounds flat: vary your pitch on key words</span> : <span className="ms-1">· your pitch moves naturally</span>}
          </div>
          <div style={{ height: 120 }} aria-label="Pitch contour chart" role="img">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={contour} margin={{ top: 4, right: 4, bottom: 0, left: -28 }}>
                <XAxis dataKey="t" tick={{ fontSize: 11 }} tickFormatter={(t) => `${Math.round(t)}s`} minTickGap={30} />
                <YAxis tick={{ fontSize: 11 }} domain={[-8, 8]} />
                <ReferenceLine y={0} stroke="#CBD5E1" />
                <Tooltip formatter={(v) => [`${v} st`, 'pitch']} labelFormatter={(t) => `${t}s`} />
                <Line type="monotone" dataKey="st" stroke="#F43F5E" dot={false} strokeWidth={2} connectNulls isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
      {heat.length > 0 && (
        <>
          <div className="small text-2 mt-3 mb-2">
            Word clarity: {counts.good} clear · {counts.check} to check · {counts.unclear} unclear
          </div>
          <div className="heatmap">
            {heat.map((h) => (
              <span key={h.index} className={`heat heat-${h.level}`} title={`${Math.round(h.confidence * 100)}% confidence`}>{h.word}</span>
            ))}
          </div>
        </>
      )}
    </section>
  )
}

export function CoherencePanel({ attempt }: { attempt: Attempt }) {
  const m = attempt.metrics
  const types = Object.entries(m.linking_by_type ?? {})
  const coverage = m.cue_card_coverage ?? []
  const relevance = m.relevance
  return (
    <section className="panel h-100 c-fluency">
      <div className="panel-title">
        <span className="chip chip-c"><i className="bi bi-signpost-split" aria-hidden="true" /> Coherence</span>
        {m.relevance_score != null && <span className="ms-auto small text-2 fw-normal">relevance {Math.round(m.relevance_score * 100)}%</span>}
      </div>
      {relevance && (
        <div className="mb-3">
          <span className="chip chip-c">
            {relevance === 'on_topic' ? 'Answered the question' : relevance === 'partly_on_topic' ? 'Partly on topic' : 'Off topic'}
          </span>
          <span className="small text-2 ms-2">measured with sentence embeddings</span>
        </div>
      )}
      {coverage.length > 0 && (
        <div className="mb-3">
          <div className="small fw-medium mb-1">Cue-card points</div>
          {coverage.map((c) => (
            <div key={c.point} className="d-flex align-items-center gap-2 small mb-1">
              <i className={`bi ${c.covered ? 'bi-check-circle-fill text-success' : 'bi-circle text-3'}`} aria-label={c.covered ? 'covered' : 'not covered'} />
              <span className={c.covered ? '' : 'text-2'}>{c.point}</span>
            </div>
          ))}
        </div>
      )}
      <div className="small fw-medium mb-1">Linking devices ({m.linking_types_used ?? 0} kinds)</div>
      {types.length ? (
        <div className="d-flex flex-column gap-1">
          {types.map(([kind, words]) => (
            <div key={kind} className="small"><span className="text-2">{LINK_LABELS[kind] ?? kind}:</span> {words.join(', ')}</div>
          ))}
        </div>
      ) : (
        <div className="small text-2">No linking words yet. Try “because”, “however” and “for example”.</div>
      )}
    </section>
  )
}

export function GrammarRangePanel({ attempt }: { attempt: Attempt }) {
  const m = attempt.metrics
  const structures = m.structures ?? []
  const missing = (m.missing_complex ?? []).slice(0, 2)
  return (
    <section className="panel h-100 c-grammar">
      <div className="panel-title">
        <span className="chip chip-c"><i className="bi bi-diagram-3" aria-hidden="true" /> Grammatical range</span>
        <span className="ms-auto small text-2 fw-normal">{m.complex_types_used ?? 0} complex kinds</span>
      </div>
      {structures.length ? (
        <div className="d-flex flex-wrap gap-2 mb-3">
          {structures.map((s) => <span key={s.key} className="chip chip-c">{s.label} ×{s.count}</span>)}
        </div>
      ) : (
        <div className="small text-2 mb-3">Mostly simple sentences in this answer.</div>
      )}
      {missing.length > 0 && (
        <div className="small">
          <span className="text-2">Next time, try </span>
          {missing.map((k, i) => <span key={k}>{i ? ' and ' : ''}{COMPLEX_LABELS[k] ?? k}</span>)}.
        </div>
      )}
    </section>
  )
}
