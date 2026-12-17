import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { Loading } from '../components/ui'
import { api, UNAUTHORISED_EVENT } from './api'
import type { User } from './types'

interface AuthState {
  user: User | null
  ready: boolean
  setUser: (user: User | null) => void
  refresh: () => Promise<void>
  logout: () => Promise<void>
}

const AuthCtx = createContext<AuthState>({
  user: null,
  ready: false,
  setUser: () => undefined,
  refresh: async () => undefined,
  logout: async () => undefined,
})

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)

  const refresh = useCallback(async () => {
    try {
      setUser((await api.me()).user)
    } catch {
      setUser(null)
    } finally {
      setReady(true)
    }
  }, [])

  useEffect(() => {
    refresh()
    const onUnauthorised = () => setUser(null)
    window.addEventListener(UNAUTHORISED_EVENT, onUnauthorised)
    return () => window.removeEventListener(UNAUTHORISED_EVENT, onUnauthorised)
  }, [refresh])

  const logout = useCallback(async () => {
    try {
      await api.logout()
    } finally {
      setUser(null)
    }
  }, [])

  return <AuthCtx.Provider value={{ user, ready, setUser, refresh, logout }}>{children}</AuthCtx.Provider>
}

export const useAuth = () => useContext(AuthCtx)

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth()
  const location = useLocation()
  if (!ready) return <Loading />
  if (!user) return <Navigate to="/welcome" replace state={{ from: location.pathname }} />
  return <>{children}</>
}
