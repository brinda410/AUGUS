import { useCallback, useEffect, useRef, useState } from 'react'
import { Offcanvas } from 'react-bootstrap'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { AttemptSummary } from '../lib/types'
import { Brand } from './ui'

const NAV = [
  { to: '/', label: 'Home', icon: 'bi-house', end: true },
  { to: '/path', label: 'My path', icon: 'bi-signpost-split' },
  { to: '/coach', label: 'Coach', icon: 'bi-bullseye' },
  { to: '/practice', label: 'Speaking', icon: 'bi-mic' },
  { to: '/reading', label: 'Reading aloud', icon: 'bi-book' },
  { to: '/words', label: 'Daily words', icon: 'bi-journal-text' },
  { to: '/dictionary', label: 'Dictionary', icon: 'bi-book' },
  { to: '/mock-test', label: 'Mock test', icon: 'bi-stopwatch' },
  { to: '/review', label: 'Review', icon: 'bi-collection' },
  { to: '/progress', label: 'Progress', icon: 'bi-graph-up-arrow' },
  { to: '/history', label: 'History', icon: 'bi-clock-history' },
]

const WIDTH = { min: 220, max: 440, default: 272 }
const RECENT = { min: 90, default: 240 }

function stored(key: string, fallback: number) {
  try {
    const v = Number(localStorage.getItem(key))
    return Number.isFinite(v) && v > 0 ? v : fallback
  } catch {
    return fallback
  }
}

function save(key: string, value: number | string) {
  try {
    localStorage.setItem(key, String(value))
  } catch {
    /* private mode */
  }
}

/** Pointer drag that reports the movement since the drag started. */
function useDrag(onMove: (dx: number, dy: number) => void, onEnd: () => void) {
  return useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault()
      const x0 = e.clientX
      const y0 = e.clientY
      document.body.classList.add('resizing')
      const move = (ev: PointerEvent) => onMove(ev.clientX - x0, ev.clientY - y0)
      const up = () => {
        document.body.classList.remove('resizing')
        window.removeEventListener('pointermove', move)
        window.removeEventListener('pointerup', up)
        onEnd()
      }
      window.addEventListener('pointermove', move)
      window.addEventListener('pointerup', up)
    },
    [onMove, onEnd],
  )
}

function UserFooter({ collapsed }: { collapsed: boolean }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  if (!user) return null
  return (
    <div className="user-row" title={collapsed ? user.name : undefined}>
      <span className="avatar" aria-hidden="true">{user.name.slice(0, 1).toUpperCase()}</span>
      <span className="nav-label flex-grow-1 text-truncate small">
        {user.name}
        {user.is_demo && <span className="chip ms-1" style={{ fontSize: '0.7rem', padding: '0 6px' }}>demo</span>}
      </span>
      <button
        className="icon-btn nav-label"
        style={{ width: 34, height: 34 }}
        onClick={async () => {
          await logout()
          navigate('/welcome')
        }}
        aria-label="Sign out"
        title="Sign out"
      >
        <i className="bi bi-box-arrow-right" aria-hidden="true" />
      </button>
    </div>
  )
}

function SidebarContent({ collapsed, onToggle, recent, onNavigate, resizable }: {
  collapsed: boolean
  onToggle?: () => void
  recent: AttemptSummary[]
  onNavigate?: () => void
  resizable?: boolean
}) {
  const [recentHeight, setRecentHeight] = useState(() => stored('augus.recentHeight', RECENT.default))
  const [recentOpen, setRecentOpen] = useState(() => stored('augus.recentOpen', 1) === 1)
  const start = useRef(recentHeight)
  const live = useRef(recentHeight)
  const onDrag = useDrag(
    useCallback((_dx: number, dy: number) => {
      const max = Math.max(RECENT.min, window.innerHeight - 260)
      live.current = Math.min(max, Math.max(RECENT.min, start.current - dy))
      setRecentHeight(live.current)
    }, []),
    useCallback(() => save('augus.recentHeight', live.current), []),
  )
  const showRecent = !collapsed && recent.length > 0

  return (
    <>
      <div className="d-flex align-items-center gap-1 mb-2" style={{ minHeight: 48 }}>
        {onToggle && (
          <button className="icon-btn" onClick={onToggle} aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}>
            <i className="bi bi-list" aria-hidden="true" />
          </button>
        )}
        {!collapsed && <Brand />}
      </div>

      <Link to="/" className="new-practice mb-2" onClick={onNavigate} aria-label="New practice">
        <i className="bi bi-plus-lg" aria-hidden="true" />
        <span className="nav-label">New practice</span>
      </Link>

      <nav className="side-nav thin-scroll" aria-label="Main">
        {NAV.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className="side-link" onClick={onNavigate} title={collapsed ? item.label : undefined}>
            <i className={`bi ${item.icon}`} aria-hidden="true" />
            <span className="nav-label">{item.label}</span>
          </NavLink>
        ))}
      </nav>

      {showRecent && (
        <div className="recent-panel" style={recentOpen ? { height: recentHeight } : undefined}>
          {resizable && recentOpen && (
            <div
              className="split-handle"
              role="separator"
              aria-orientation="horizontal"
              aria-label="Drag to resize the recent list"
              onPointerDown={(e) => {
                start.current = recentHeight
                onDrag(e)
              }}
            />
          )}
          <button
            className="sidebar-section section-toggle"
            onClick={() => {
              setRecentOpen((o) => {
                save('augus.recentOpen', o ? 0 : 1)
                return !o
              })
            }}
            aria-expanded={recentOpen}
          >
            <i className={`bi ${recentOpen ? 'bi-chevron-down' : 'bi-chevron-right'}`} aria-hidden="true" />
            Recent
            <span className="ms-auto text-3">{recent.length}</span>
          </button>
          {recentOpen && (
            <div className="recent-list thin-scroll">
              {recent.map((a) => (
                <NavLink key={a.id} to={`/report/${a.id}`} className="recent-link" onClick={onNavigate} title={a.question_text}>
                  {a.question_text}
                </NavLink>
              ))}
            </div>
          )}
        </div>
      )}
      {!showRecent && <div className="flex-grow-1" />}

      <div className="sidebar-foot">
        <NavLink to="/settings" className="side-link" onClick={onNavigate} title={collapsed ? 'Settings' : undefined}>
          <i className="bi bi-gear" aria-hidden="true" />
          <span className="nav-label">Settings</span>
        </NavLink>
        <UserFooter collapsed={collapsed} />
      </div>
    </>
  )
}

export default function Layout() {
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem('augus.sidebar') === 'collapsed'
    } catch {
      return false
    }
  })
  const [width, setWidth] = useState(() => stored('augus.sidebarWidth', WIDTH.default))
  const [mobileOpen, setMobileOpen] = useState(false)
  const [recent, setRecent] = useState<AttemptSummary[]>([])
  const start = useRef(width)
  const live = useRef(width)

  useEffect(() => {
    api.attempts(30).then(setRecent).catch(() => setRecent([]))
  }, [location.pathname])

  const toggle = () => {
    setCollapsed((c) => {
      save('augus.sidebar', c ? 'open' : 'collapsed')
      return !c
    })
  }

  const onDrag = useDrag(
    useCallback((dx: number) => {
      live.current = Math.min(WIDTH.max, Math.max(WIDTH.min, start.current + dx))
      setWidth(live.current)
    }, []),
    useCallback(() => save('augus.sidebarWidth', live.current), []),
  )

  return (
    <div className="app-shell">
      <aside className={`sidebar desktop ${collapsed ? 'collapsed' : ''}`} style={collapsed ? undefined : { width }}>
        <SidebarContent collapsed={collapsed} onToggle={toggle} recent={recent} resizable />
        {!collapsed && (
          <div
            className="width-handle"
            role="separator"
            aria-orientation="vertical"
            aria-label="Drag to resize the menu"
            title="Drag to resize · double-click to reset"
            onPointerDown={(e) => {
              start.current = width
              onDrag(e)
            }}
            onDoubleClick={() => {
              setWidth(WIDTH.default)
              save('augus.sidebarWidth', WIDTH.default)
            }}
          />
        )}
      </aside>

      <Offcanvas show={mobileOpen} onHide={() => setMobileOpen(false)} style={{ width: 300, background: 'var(--ag-surface)', border: 0 }}>
        <Offcanvas.Body className="d-flex flex-column p-2">
          <div className="sidebar w-100 p-1" style={{ height: '100%', position: 'static' }}>
            <SidebarContent collapsed={false} recent={recent} onNavigate={() => setMobileOpen(false)} />
          </div>
        </Offcanvas.Body>
      </Offcanvas>

      <div className="main">
        <header className="topbar d-lg-none">
          <button className="icon-btn" onClick={() => setMobileOpen(true)} aria-label="Open menu">
            <i className="bi bi-list" aria-hidden="true" />
          </button>
          <Brand />
        </header>
        <main id="content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
