import { useCallback, useEffect, useState } from 'react'
import { Alert, Button } from 'react-bootstrap'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { BandGrid, HowScored, Metric, RewriteBlock, SayItAgain, TranscriptPlayer } from '../components/report'
import { ConfirmModal, ErrorState, Loading, useToast } from '../components/ui'
import { api } from '../lib/api'
import { band, CRITERIA, errorLabel, PART_LABEL, when } from '../lib/format'
import type { Attempt, GrammarIssue } from '../lib/types'

function FeedbackNotice({ status }: { status: Attempt['feedback_status'] }) {
  if (status === 'ok') return null
  const text = {
    disabled: 'Grammar, vocabulary, coherence and the band-up rewrite need the language check. Add a free Gemini API key to backend/.env and restart the server; new answers will include them.',
    failed: 'The language check didn’t respond for this answer, so grammar and vocabulary feedback are missing. Delivery measurements below are complete.',
    too_short: 'This answer was too short for a reliable language check. Aim for at least 25 words.',
  }[status]
  return (
    <Alert variant="light" className="rounded-4 border d-flex gap-2 align-items-start">
      <i className="bi bi-info-circle mt-1" aria-hidden="true" />
      <div>{text}</div>
    </Alert>
  )
}

export default function Report() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const toast = useToast()
  const [attempt, setAttempt] = useState<Attempt | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [retryIssue, setRetryIssue] = useState<GrammarIssue | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const load = useCallback(() => {
    setError(null)
    setAttempt(null)
    api.attempt(id).then(setAttempt).catch((e) => setError(e.message))
  }, [id])
  useEffect(load, [load])

  if (error) return <div className="page"><ErrorState message={error} onRetry={load} /></div>
  if (!attempt) return <div className="page"><Loading label="Loading report" /></div>

  const m = attempt.metrics
  const fb = attempt.feedback

  const remove = async () => {
    setDeleting(true)
    try {
      await api.deleteAttempt(attempt.id)
      toast('Answer and recording deleted')
      navigate('/history')
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Could not delete', 'danger')
      setDeleting(false)
      setConfirm(false)
    }
  }

  return (
    <div className="page">
      <div className="d-flex flex-wrap justify-content-between align-items-start gap-3 mt-3 mb-4">
        <div style={{ maxWidth: 680 }}>
          <div className="d-flex gap-2 flex-wrap mb-2">
            <span className="chip">{PART_LABEL[attempt.part]}</span>
            <span className="chip">{when(attempt.created_at)}</span>
            {attempt.session_id && (
              <Link to={`/session/${attempt.session_id}`} className="chip">
                <i className="bi bi-stopwatch" aria-hidden="true" /> Mock test
              </Link>
            )}
          </div>
          <h1 className="h3 font-display fw-normal mb-0">{attempt.question_text}</h1>
        </div>
        <div className="d-flex gap-2">
          {attempt.question && (
            <Link to={`/practice/${attempt.part}?q=${attempt.question.id}`} className="btn btn-dark">
              <i className="bi bi-arrow-repeat me-1" aria-hidden="true" />
              Answer again
            </Link>
          )}
          <button className="icon-btn" onClick={() => setConfirm(true)} aria-label="Delete this answer">
            <i className="bi bi-trash" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Scores */}
      <section className="mb-4">
        <div className="d-flex flex-wrap align-items-end justify-content-between gap-2 mb-3">
          <div>
            <div className="text-2 small">Overall estimate</div>
            <div className="font-display gradient-text" style={{ fontSize: '2.6rem', lineHeight: 1.1 }}>
              {attempt.bands.overall ? `${attempt.bands.overall.low.toFixed(1)}–${attempt.bands.overall.high.toFixed(1)}` : 'Partial'}
            </div>
          </div>
          <HowScored bands={attempt.bands} />
        </div>
        {attempt.bands.reason && <Alert variant="light" className="rounded-4 border">{attempt.bands.reason}</Alert>}
        <BandGrid bands={attempt.bands} />
      </section>

      <FeedbackNotice status={attempt.feedback_status} />

      {/* Listen back */}
      <section className="panel mb-4">
        <div className="panel-title">
          <i className="bi bi-headphones" aria-hidden="true" /> Listen back
        </div>
        <TranscriptPlayer attempt={attempt} />
      </section>

      {/* Delivery and vocabulary */}
      <div className="row g-3 mb-4">
        <div className="col-lg-6">
          <section className="panel h-100 c-fluency">
            <div className="panel-title">
              <span className="chip chip-c">
                <i className="bi bi-wind" aria-hidden="true" /> Fluency
              </span>
              <span className="ms-auto small text-2 fw-normal">band {band(attempt.bands.fluency?.mid)}</span>
            </div>
            <div className="row g-3">
              <div className="col-6"><Metric value={`${Math.round(m.speech_rate_wpm)}`} label="words per minute" hint="Including pauses. Confident speakers are often around 120–160." /></div>
              <div className="col-6"><Metric value={`${m.mean_length_of_run}`} label="words between pauses" hint="Longer runs sound more fluent." /></div>
              <div className="col-6"><Metric value={`${m.long_pause_count}`} label="pauses of 1 s or more" /></div>
              <div className="col-6"><Metric value={`${m.fillers_per_min}`} label="fillers per minute" hint="um, uh, er…" /></div>
              <div className="col-6"><Metric value={`${m.repetition_count}`} label="repeated words" /></div>
              <div className="col-6"><Metric value={`${m.start_delay_s.toFixed(1)} s`} label="before you started" /></div>
            </div>
          </section>
        </div>
        <div className="col-lg-6">
          <section className="panel h-100 c-lexical">
            <div className="panel-title">
              <span className="chip chip-c">
                <i className="bi bi-book" aria-hidden="true" /> Vocabulary
              </span>
              <span className="ms-auto small text-2 fw-normal">band {band(attempt.bands.lexical?.mid)}</span>
            </div>
            <div className="row g-3 mb-3">
              <div className="col-6"><Metric value={`${m.lexical_diversity_mtld}`} label="lexical diversity (MTLD)" hint="Higher means more varied word choice." /></div>
              <div className="col-6"><Metric value={`${Math.round(m.less_common_share * 100)}%`} label="less common words" /></div>
            </div>
            {m.less_common_words.length > 0 ? (
              <div className="d-flex flex-wrap gap-2">
                {m.less_common_words.slice(0, 16).map((w) => (
                  <span key={w} className="chip chip-c">{w}</span>
                ))}
              </div>
            ) : (
              <div className="small text-2">No less common words yet. Try a precise adjective or a topic-specific noun next time.</div>
            )}
            <hr />
            <div className="c-pronunciation">
              <div className="d-flex align-items-center gap-2 mb-2">
                <span className="chip chip-c"><i className="bi bi-soundwave" aria-hidden="true" /> Clarity</span>
                <span className="small text-2">pronunciation proxy · band {band(attempt.bands.pronunciation?.mid)}</span>
              </div>
              <div className="small text-2 mb-2">
                {Math.round(m.mean_word_confidence * 100)}% average recognition confidence.{' '}
                {m.unclear_words.length ? 'Words that were hard to recognise:' : 'Every word was recognised clearly.'}
              </div>
              <div className="d-flex flex-wrap gap-2">
                {m.unclear_words.slice(0, 12).map((w) => (
                  <span key={w} className="chip chip-c">{w}</span>
                ))}
              </div>
            </div>
          </section>
        </div>
      </div>

      {fb && (
        <>
          {/* Grammar */}
          <section className="panel mb-4 c-grammar">
            <div className="panel-title">
              <span className="chip chip-c"><i className="bi bi-diagram-3" aria-hidden="true" /> Grammar</span>
              <span className="ms-auto small text-2 fw-normal">
                {fb.grammar.length} {fb.grammar.length === 1 ? 'issue' : 'issues'} · band {band(attempt.bands.grammar?.mid)}
              </span>
            </div>
            {fb.grammar.length === 0 ? (
              <div className="text-2">No grammar errors found in this answer.</div>
            ) : (
              fb.grammar.map((g, i) => (
                <div key={i} className="list-row align-items-start flex-wrap">
                  <div className="flex-grow-1" style={{ minWidth: 240 }}>
                    <div className="small text-2 mb-1">{errorLabel(g.error_type)}</div>
                    <div>
                      <span className="text-decoration-line-through text-3">{g.quote}</span>
                      <i className="bi bi-arrow-right mx-2 text-3" aria-hidden="true" />
                      <span className="fw-medium">{g.correction}</span>
                    </div>
                    <div className="small text-2 mt-1">{g.explanation}</div>
                  </div>
                  <Button variant="outline-dark" size="sm" onClick={() => setRetryIssue(g)}>
                    <i className="bi bi-mic me-1" aria-hidden="true" />
                    Say it again
                  </Button>
                </div>
              ))
            )}
            {m.dropped_unverified_feedback > 0 && (
              <div className="small text-3 mt-2">
                {m.dropped_unverified_feedback} suggestion(s) were removed because they quoted words not found in your recording.
              </div>
            )}
          </section>

          <div className="row g-3 mb-4">
            <div className="col-lg-6">
              <section className="panel h-100 c-lexical">
                <div className="panel-title"><i className="bi bi-lightbulb" aria-hidden="true" /> Better word choices</div>
                {fb.vocabulary.length === 0 ? (
                  <div className="text-2">Your word choices fit well here.</div>
                ) : (
                  fb.vocabulary.map((v, i) => (
                    <div key={i} className="mb-3">
                      <span className="text-3">{v.quote}</span>
                      <i className="bi bi-arrow-right mx-2 text-3" aria-hidden="true" />
                      <span className="chip chip-c">{v.better}</span>
                      <div className="small text-2 mt-1">{v.why}</div>
                    </div>
                  ))
                )}
              </section>
            </div>
            <div className="col-lg-6">
              <section className="panel h-100 c-fluency">
                <div className="panel-title"><i className="bi bi-signpost-split" aria-hidden="true" /> Coherence</div>
                <div className="mb-2">
                  <span className="chip chip-c">
                    {fb.coherence.relevance === 'on_topic' ? 'Answered the question' : fb.coherence.relevance === 'partly_on_topic' ? 'Partly on topic' : 'Off topic'}
                  </span>
                </div>
                <div className="small text-2 mb-2">
                  Linking words used: {fb.coherence.linking_words_used.length ? fb.coherence.linking_words_used.join(', ') : 'none'}
                </div>
                <ul className="mb-0 ps-3">
                  {fb.coherence.notes.map((n, i) => (
                    <li key={i} className="mb-1">{n}</li>
                  ))}
                </ul>
              </section>
            </div>
          </div>

          {/* Band-up rewrite */}
          {fb.rewrite && (
            <section className="panel mb-4">
              <div className="panel-title">
                <i className="bi bi-stars" aria-hidden="true" /> Your answer, one band higher
              </div>
              <p className="small text-2">Same ideas, stronger language. Highlighted parts are the changes worth copying.</p>
              <RewriteBlock attempt={attempt} />
            </section>
          )}

          {/* Next steps */}
          {fb.tips.length > 0 && (
            <section className="soft-card mb-4">
              <div className="panel-title mb-3"><i className="bi bi-flag" aria-hidden="true" /> Next time, focus on</div>
              <div className="d-flex flex-column gap-2">
                {fb.tips.map((t, i) => {
                  const meta = CRITERIA.find((c) => c.key === t.criterion)
                  return (
                    <div key={i} className="d-flex gap-3 align-items-start">
                      <span className={`chip chip-c c-${t.criterion}`} style={{ minWidth: 104, justifyContent: 'center' }}>{meta?.short}</span>
                      <span>{t.tip}</span>
                    </div>
                  )
                })}
              </div>
            </section>
          )}
        </>
      )}

      {retryIssue && <SayItAgain attemptId={attempt.id} issue={retryIssue} show={!!retryIssue} onHide={() => setRetryIssue(null)} />}
      <ConfirmModal
        show={confirm}
        title="Delete this answer?"
        body="The recording, transcript and feedback will be permanently deleted. This can’t be undone."
        confirmLabel="Delete"
        busy={deleting}
        onConfirm={remove}
        onHide={() => setConfirm(false)}
      />
    </div>
  )
}
