import { createContext, useCallback, useContext, useId, useState, type ReactNode } from 'react'
import { Button, Modal, Spinner, Toast, ToastContainer } from 'react-bootstrap'
import { Link } from 'react-router-dom'

/* ------------------------------------------------------------------ Logo */

export function LogoMark({ size = 30 }: { size?: number }) {
  // Unique gradient id per instance: a hidden copy (e.g. the desktop sidebar on phones) must not own the only definition
  const gradient = `augus-g-${useId().replace(/:/g, '')}`
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#4F46E5" />
          <stop offset="0.55" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#EC4899" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="9" fill={`url(#${gradient})`} />
      {/* a voice waveform: the bars rise to a peak like a spoken stress */}
      <g stroke="#fff" strokeWidth="2.6" strokeLinecap="round">
        <line x1="8" y1="14" x2="8" y2="18" />
        <line x1="12" y1="11" x2="12" y2="21" />
        <line x1="16" y1="7.5" x2="16" y2="24.5" />
        <line x1="20" y1="11" x2="20" y2="21" />
        <line x1="24" y1="14" x2="24" y2="18" />
      </g>
    </svg>
  )
}

export function Brand() {
  return (
    <Link to="/" className="brand" aria-label="AUGUS home">
      <LogoMark />
      <span className="brand-word">AUGUS</span>
    </Link>
  )
}

/* ------------------------------------------------------------------ Toasts */

type ToastKind = 'success' | 'danger' | 'info'
interface ToastItem {
  id: number
  kind: ToastKind
  text: string
}
const ToastCtx = createContext<(text: string, kind?: ToastKind) => void>(() => undefined)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const push = useCallback((text: string, kind: ToastKind = 'success') => {
    const id = Date.now() + Math.random()
    setItems((all) => [...all, { id, kind, text }])
  }, [])
  const icon = { success: 'bi-check-circle', danger: 'bi-exclamation-triangle', info: 'bi-info-circle' }
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <ToastContainer position="bottom-center" className="p-3" style={{ position: 'fixed', zIndex: 2000 }}>
        {items.map((t) => (
          <Toast
            key={t.id}
            onClose={() => setItems((all) => all.filter((x) => x.id !== t.id))}
            delay={4500}
            autohide
            className="border-0 rounded-pill shadow"
            style={{ background: '#1f1f1f', color: '#fff', width: 'auto', maxWidth: 520 }}
          >
            <Toast.Body className="d-flex align-items-center gap-2 px-3">
              <i className={`bi ${icon[t.kind]}`} aria-hidden="true" />
              <span>{t.text}</span>
            </Toast.Body>
          </Toast>
        ))}
      </ToastContainer>
    </ToastCtx.Provider>
  )
}

export const useToast = () => useContext(ToastCtx)

/* ------------------------------------------------------------------ Confirm dialog */

export function ConfirmModal(props: {
  show: boolean
  title: string
  body: ReactNode
  confirmLabel: string
  busy?: boolean
  onConfirm: () => void
  onHide: () => void
}) {
  return (
    <Modal show={props.show} onHide={props.onHide} centered>
      <Modal.Body className="p-4">
        <h2 className="h5 font-display mb-2">{props.title}</h2>
        <div className="text-2">{props.body}</div>
        <div className="d-flex justify-content-end gap-2 mt-4">
          <Button variant="link" className="text-decoration-none" onClick={props.onHide} disabled={props.busy}>
            Cancel
          </Button>
          <Button variant="danger" onClick={props.onConfirm} disabled={props.busy}>
            {props.busy && <Spinner size="sm" className="me-2" />}
            {props.confirmLabel}
          </Button>
        </div>
      </Modal.Body>
    </Modal>
  )
}

/* ------------------------------------------------------------------ States */

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="d-flex align-items-center justify-content-center gap-2 py-5 text-2" role="status">
      <Spinner size="sm" />
      <span>{label}</span>
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <i className="bi bi-cloud-slash" aria-hidden="true" />
      </div>
      <h2 className="h5 font-display">Something didn’t load</h2>
      <p className="text-2 mx-auto" style={{ maxWidth: 440 }}>
        {message}
      </p>
      {onRetry && (
        <Button variant="dark" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function EmptyState(props: { icon: string; title: string; body: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <i className={`bi ${props.icon}`} aria-hidden="true" />
      </div>
      <h2 className="h5 font-display">{props.title}</h2>
      <p className="text-2 mx-auto" style={{ maxWidth: 440 }}>
        {props.body}
      </p>
      {props.action}
    </div>
  )
}

export function PageTitle({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="d-flex flex-wrap align-items-end justify-content-between gap-3 mb-4 mt-2">
      <div>
        <h1 className="h2 font-display mb-1">{title}</h1>
        {subtitle && <div className="text-2">{subtitle}</div>}
      </div>
      {actions && <div className="d-flex gap-2 flex-wrap">{actions}</div>}
    </div>
  )
}
