import { useState, type FormEvent } from 'react'
import { Alert, Button, Form, Spinner } from 'react-bootstrap'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Brand } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { usePrefs } from '../lib/settings'

export function DemoButton({ variant = 'outline-dark', size }: { variant?: string; size?: 'lg' | 'sm' }) {
  const { setUser } = useAuth()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const start = async () => {
    setBusy(true)
    setError(null)
    try {
      const { user } = await api.demo()
      setUser(user)
      navigate('/progress')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start the demo.')
      setBusy(false)
    }
  }
  return (
    <>
      <Button variant={variant} size={size} onClick={start} disabled={busy}>
        {busy ? <Spinner size="sm" className="me-2" /> : <i className="bi bi-play-circle me-2" aria-hidden="true" />}
        Try the demo
      </Button>
      {error && <div className="small text-danger mt-2">{error}</div>}
    </>
  )
}

export default function Auth({ mode }: { mode: 'login' | 'register' }) {
  const { user, setUser } = useAuth()
  const [, setPrefs] = usePrefs()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const from = (location.state as { from?: string } | null)?.from ?? '/'

  if (user) return <Navigate to={from} replace />

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const result = mode === 'login' ? await api.login(email, password) : await api.register(email, name, password)
      if (mode === 'register') setPrefs({ name })
      setUser(result.user)
      navigate(mode === 'register' ? '/' : from, { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
      setBusy(false)
    }
  }

  const register = mode === 'register'
  return (
    <div className="auth-shell">
      <div className="auth-card">
        <div className="mb-4"><Brand /></div>
        <h1 className="h3 font-display mb-1">{register ? 'Create your account' : 'Welcome back'}</h1>
        <p className="text-2 mb-4">{register ? 'Your recordings and results stay private to your account.' : 'Sign in to keep practising.'}</p>
        {error && <Alert variant="danger" className="rounded-4">{error}</Alert>}
        <Form onSubmit={submit} noValidate={false}>
          {register && (
            <Form.Group className="mb-3" controlId="name">
              <Form.Label>Name</Form.Label>
              <Form.Control value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} autoComplete="name" />
            </Form.Group>
          )}
          <Form.Group className="mb-3" controlId="email">
            <Form.Label>E-mail</Form.Label>
            <Form.Control type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
          </Form.Group>
          <Form.Group className="mb-4" controlId="password">
            <Form.Label>Password</Form.Label>
            <Form.Control
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={register ? 10 : 1}
              maxLength={128}
              autoComplete={register ? 'new-password' : 'current-password'}
            />
            {register && <Form.Text>At least 10 characters. A short phrase works well.</Form.Text>}
          </Form.Group>
          <Button type="submit" variant="dark" className="w-100" disabled={busy}>
            {busy && <Spinner size="sm" className="me-2" />}
            {register ? 'Create account' : 'Sign in'}
          </Button>
        </Form>
        <div className="d-flex align-items-center gap-2 my-4 text-3 small"><hr className="flex-grow-1" />or<hr className="flex-grow-1" /></div>
        <div className="d-grid"><DemoButton /></div>
        <p className="text-center small text-2 mt-4 mb-0">
          {register ? (
            <>Already have an account? <Link to="/login">Sign in</Link></>
          ) : (
            <>New to AUGUS? <Link to="/register">Create an account</Link></>
          )}
        </p>
      </div>
    </div>
  )
}
