import { useEffect, useState } from 'react'
import { Button, Form } from 'react-bootstrap'
import { AccountSettings } from '../components/AccountSettings'
import { StorageSettings } from '../components/StorageSettings'
import { ConfirmModal, PageTitle, useToast } from '../components/ui'
import { api } from '../lib/api'
import { usePrefs } from '../lib/settings'
import { englishVoices, speak, ttsSupported } from '../lib/tts'
import type { Health } from '../lib/types'

function StatusRow({ ok, label, detail }: { ok: boolean | null; label: string; detail: string }) {
  const icon = ok == null ? 'bi-hourglass-split text-2' : ok ? 'bi-check-circle text-success' : 'bi-exclamation-circle text-warning'
  return (
    <div className="list-row">
      <i className={`bi ${icon} fs-5`} aria-hidden="true" />
      <div>
        <div className="fw-medium">{label}</div>
        <div className="small text-2">{detail}</div>
      </div>
    </div>
  )
}

export default function Settings() {
  const [prefs, update] = usePrefs()
  const toast = useToast()
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(englishVoices())
  const [health, setHealth] = useState<Health | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [name, setName] = useState(prefs.name)

  useEffect(() => {
    if (!ttsSupported) return
    const refresh = () => setVoices(englishVoices())
    window.speechSynthesis.addEventListener('voiceschanged', refresh)
    return () => window.speechSynthesis.removeEventListener('voiceschanged', refresh)
  }, [])

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setHealthError(e.message))
  }, [])

  const saveName = (e: React.FormEvent) => {
    e.preventDefault()
    const trimmed = name.trim().slice(0, 40)
    update({ name: trimmed })
    toast(trimmed ? `Saved. Hello, ${trimmed}.` : 'Name cleared')
  }

  const deleteAll = async () => {
    setBusy(true)
    try {
      await api.deleteAll()
      toast('All recordings and results deleted')
      setConfirm(false)
    } catch (e) {
      toast(e instanceof Error ? e.message : 'Could not delete data', 'danger')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page" style={{ maxWidth: 760 }}>
      <PageTitle title="Settings" />

      <AccountSettings />

      <section className="panel mb-4">
        <div className="panel-title">Greeting</div>
        <Form onSubmit={saveName} className="d-flex gap-2 flex-wrap">
          <Form.Control value={name} onChange={(e) => setName(e.target.value)} placeholder="Your first name" aria-label="Your first name" maxLength={40} style={{ maxWidth: 320 }} />
          <Button type="submit" variant="dark">Save</Button>
        </Form>
        <div className="small text-2 mt-2">Used for your greeting on the home page. Stored only in this browser.</div>
      </section>

      <section className="panel mb-4">
        <div className="panel-title">Examiner</div>
        <Form.Check type="switch" id="read-aloud" label="Read questions aloud" checked={prefs.readAloud} onChange={(e) => update({ readAloud: e.target.checked })} className="mb-2" />
        <Form.Check type="switch" id="show-text" label="Show question text during the mock test" checked={prefs.showQuestionText} onChange={(e) => update({ showQuestionText: e.target.checked })} className="mb-3" />
        {ttsSupported ? (
          <div className="row g-3 align-items-end">
            <div className="col-md-7">
              <Form.Label className="small text-2">Voice</Form.Label>
              <Form.Select value={prefs.voiceURI} onChange={(e) => update({ voiceURI: e.target.value })}>
                <option value="">Automatic (British English)</option>
                {voices.map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {v.name} ({v.lang}){v.lang.toLowerCase().replace('_', '-') === 'en-gb' ? ' · British' : ''}
                  </option>
                ))}
              </Form.Select>
            </div>
            <div className="col-md-5">
              <Form.Label className="small text-2">Speed {prefs.rate.toFixed(2)}×</Form.Label>
              <Form.Range min={0.7} max={1.2} step={0.05} value={prefs.rate} onChange={(e) => update({ rate: Number(e.target.value) })} />
            </div>
            <div className="col-12">
              <Button variant="outline-dark" size="sm" onClick={() => speak('Let’s talk about your hometown. Where is your hometown?')}>
                <i className="bi bi-volume-up me-1" aria-hidden="true" /> Test voice
              </Button>
            </div>
          </div>
        ) : (
          <div className="small text-2">This browser can’t read questions aloud. Questions are shown as text instead.</div>
        )}
      </section>

      <section className="panel mb-4">
        <div className="panel-title">System status</div>
        {healthError ? (
          <StatusRow ok={false} label="Server not reachable" detail={healthError} />
        ) : (
          <>
            <StatusRow
              ok={health ? !health.speech_model.error : null}
              label={`Speech recognition · ${health?.speech_model.name ?? '…'}`}
              detail={health?.speech_model.error ? `Failed to load: ${health.speech_model.error}` : health?.speech_model.loaded ? 'Loaded and ready.' : 'Loads automatically with your first answer.'}
            />
            <StatusRow
              ok={health ? health.feedback.enabled : null}
              label="Language check (grammar, vocabulary, rewrite)"
              detail={health?.feedback.enabled ? `On · ${health.feedback.model}` : 'Off. Add GEMINI_API_KEY to backend/.env and restart the server to turn it on.'}
            />
            <StatusRow
              ok={health ? !!health.pronunciation_model : null}
              label="Pronunciation model"
              detail={health?.pronunciation_model ? `Trained model ${health.pronunciation_model}` : 'Not installed: using the recognition-confidence proxy.'}
            />
            <StatusRow
              ok={health ? health.embeddings : null}
              label="Relevance check (sentence embeddings)"
              detail={health?.embeddings ? 'On · bge-small (ONNX)' : 'Off'}
            />
          </>
        )}
      </section>

      <StorageSettings />

      <section className="panel mb-4">
        <div className="panel-title">Your data</div>
        <p className="text-2 small">
          Recordings, transcripts and results are private to your account and stored on the AUGUS server. Recordings are deleted
          automatically after the retention period. When the language check is on, the transcript text (not the audio) is sent to
          the Gemini API for analysis.
        </p>
        <Button variant="outline-danger" onClick={() => setConfirm(true)}>
          <i className="bi bi-trash me-1" aria-hidden="true" /> Delete all recordings and results
        </Button>
      </section>

      <ConfirmModal
        show={confirm}
        title="Delete everything?"
        body="Every recording, transcript, report and progress point will be permanently deleted. This can’t be undone."
        confirmLabel="Delete everything"
        busy={busy}
        onConfirm={deleteAll}
        onHide={() => setConfirm(false)}
      />
    </div>
  )
}
