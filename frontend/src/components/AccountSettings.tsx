import { useState, type FormEvent } from 'react'
import { Alert, Button, Form, Modal, Spinner } from 'react-bootstrap'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useToast } from './ui'

export function AccountSettings() {
  const { user, setUser } = useAuth()
  const toast = useToast()
  const navigate = useNavigate()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deletePassword, setDeletePassword] = useState('')
  const [deleteError, setDeleteError] = useState<string | null>(null)

  if (!user) return null

  const changePassword = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.changePassword(current, next)
      setCurrent('')
      setNext('')
      toast('Password changed. Other devices were signed out.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not change the password.')
    } finally {
      setBusy(false)
    }
  }

  const saveTarget = async (value: number) => {
    try {
      setUser(await api.updateProfile({ target_band: value }))
      toast(`Target band set to ${value.toFixed(1)}`)
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not save', 'danger')
    }
  }

  const saveTraining = async (value: boolean) => {
    try {
      setUser(await api.updateProfile({ allow_training_use: value }))
    } catch (err) {
      toast(err instanceof Error ? err.message : 'Could not save', 'danger')
    }
  }

  const deleteAccount = async () => {
    setBusy(true)
    setDeleteError(null)
    try {
      await api.deleteAccount(deletePassword)
      setUser(null)
      navigate('/welcome')
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : 'Could not delete the account.')
      setBusy(false)
    }
  }

  return (
    <section className="panel mb-4">
      <div className="panel-title">Account</div>
      <div className="list-row">
        <i className="bi bi-person-circle fs-5 text-2" aria-hidden="true" />
        <div className="flex-grow-1">
          <div className="fw-medium">{user.name}</div>
          <div className="small text-2">{user.is_demo ? 'Demo account · deleted automatically after 24 hours' : user.email}</div>
        </div>
      </div>

      <div className="row g-3 mt-1 mb-3 align-items-end">
        <div className="col-sm-6">
          <Form.Label className="small text-2">Target band</Form.Label>
          <Form.Select value={user.target_band} onChange={(e) => saveTarget(Number(e.target.value))}>
            {[5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9].map((b) => <option key={b} value={b}>{b.toFixed(1)}</option>)}
          </Form.Select>
        </div>
      </div>
      <Form.Check
        type="switch"
        id="training-opt-in"
        className="mb-3"
        label="Allow my recordings to be used to improve AUGUS models (off by default)"
        checked={user.allow_training_use}
        onChange={(e) => saveTraining(e.target.checked)}
      />

      {!user.is_demo && (
        <Form onSubmit={changePassword} className="mb-3">
          <div className="small fw-medium mb-2">Change password</div>
          {error && <Alert variant="danger" className="rounded-4 py-2 small">{error}</Alert>}
          <div className="row g-2">
            <div className="col-sm-5">
              <Form.Control type="password" placeholder="Current password" aria-label="Current password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" required />
            </div>
            <div className="col-sm-5">
              <Form.Control type="password" placeholder="New password (10+ characters)" aria-label="New password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" minLength={10} required />
            </div>
            <div className="col-sm-2 d-grid">
              <Button type="submit" variant="dark" disabled={busy}>Save</Button>
            </div>
          </div>
        </Form>
      )}

      <div className="d-flex flex-wrap gap-2">
        <a className="btn btn-outline-dark" href={api.exportUrl} download>
          <i className="bi bi-download me-1" aria-hidden="true" /> Export my data (JSON)
        </a>
        <Button variant="outline-danger" onClick={() => setDeleting(true)}>
          <i className="bi bi-person-x me-1" aria-hidden="true" /> Delete account
        </Button>
      </div>

      <Modal show={deleting} onHide={() => setDeleting(false)} centered>
        <Modal.Body className="p-4">
          <h2 className="h5 font-display mb-2">Delete your account?</h2>
          <p className="text-2">Your account, recordings, reports, review cards and progress are permanently deleted. This can’t be undone.</p>
          {deleteError && <Alert variant="danger" className="rounded-4 py-2 small">{deleteError}</Alert>}
          {!user.is_demo && (
            <Form.Control type="password" placeholder="Confirm with your password" aria-label="Password" value={deletePassword} onChange={(e) => setDeletePassword(e.target.value)} autoComplete="current-password" className="mb-3" />
          )}
          <div className="d-flex justify-content-end gap-2">
            <Button variant="link" className="text-decoration-none" onClick={() => setDeleting(false)}>Cancel</Button>
            <Button variant="danger" onClick={deleteAccount} disabled={busy || (!user.is_demo && !deletePassword)}>
              {busy && <Spinner size="sm" className="me-2" />}Delete account
            </Button>
          </div>
        </Modal.Body>
      </Modal>
    </section>
  )
}
