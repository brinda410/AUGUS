import { useEffect, useState } from 'react'
import { Offcanvas } from 'react-bootstrap'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import type { AttemptSummary } from '../lib/types'
import { Brand } from './ui'

const NAV = [
  { to: '/', label: 'Home', icon: 'bi-house', end: true },
  { to: '/coach', label: 'Coach', icon: 'bi-bullseye' },
  { to: '/practice', label: 'Practice', icon: 'bi-mic' },
  { to: '/mock-test', label: 'Mock test', icon: 'bi-stopwatch' },
  { to: '/review', label: 'Review', icon: 'bi-collection' },
  { to: '/progress', label: 'Progress', icon: 'bi-graph-up-arrow' },
  { to: '/history', label: 'History', icon: 'bi-clock-history' },
]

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

function SidebarContent({ collapsed, onToggle, recent, onNavigate }: {
  collapsed: boolean
  onToggle?: () => void
  recent: AttemptSummary[]
  onNavigate?: () => void
}) {
  return (
    <>
      <div className="d-flex align-items-center gap-1 mb-3" style={{ minHeight: 48 }}>
        {onToggle && (
          <button className="icon-btn" onClick={onToggle} aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}>
            <i className="bi bi-list" aria-hidden="true" />
          </button>
        )}
        {!collapsed && <Brand />}
      </div>

      <Link to="/" className="new-practice mb-3" onClick={onNavigate} aria-label="New practice">
        <i className="bi bi-plus-lg" aria-hidden="true" />
        <span className="nav-label">New practice</span>
      </Link>

      <nav className="d-flex flex-column gap-1" aria-label="Main">
        {NAV.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className="side-link" onClick={onNavigate} title={collapsed ? item.label : undefined}>
            <i className={`bi ${item.icon}`} aria-hidden="true" />
            <span className="nav-label">{item.label}</span>
          </NavLink>
        ))}
      </nav>

      {recent.length > 0 && (
        <div className="sidebar-section-wrap flex-grow-1 overflow-auto mt-2" style={{ minHeight: 0 }}>
          <div className="sidebar-section">Recent</div>
          {!collapsed &&
            recent.map((a) => (
              <NavLink key={a.id} to={`/report/${a.id}`} className="recent-link" onClick={onNavigate} title={a.question_text}>
                {a.question_text}
              </NavLink>
            ))}
        </div>
      )}
      {recent.length === 0 && <div className="flex-grow-1" />}

      <div className="pt-2">
        <NavLink to="/settings" className="side-link" onClick={onNavigate} title={collapsed ? 'Settings' : undefined}>
          <i className="bi bi-gear" aria-hidden="true" />
          <span className="nav-label">Settings</span>
        </NavLink>
        <UserFooter collapsed={collapsed} />
        <div className="sidebar-footer-text small text-3 px-3 pt-2">
          © {new Date().getFullYear()} AUGUS · Scores are estimates, not official IELTS results
        </div>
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
  const [mobileOpen, setMobileOpen] = useState(false)
  const [recent, setRecent] = useState<AttemptSummary[]>([])

  useEffect(() => {
    api.attempts(8).then(setRecent).catch(() => setRecent([]))
  }, [location.pathname])

  const toggle = () => {
    setCollapsed((c) => {
      try {
        localStorage.setItem('augus.sidebar', c ? 'open' : 'collapsed')
      } catch {
        /* ignore */
      }
      return !c
    })
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar desktop ${collapsed ? 'collapsed' : ''}`}>
        <SidebarContent collapsed={collapsed} onToggle={toggle} recent={recent} />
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
