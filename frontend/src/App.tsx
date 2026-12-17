import { lazy, Suspense, useEffect } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import Home from './pages/Home'
import NotFound from './pages/NotFound'
import Practice from './pages/Practice'

const History = lazy(() => import('./pages/History'))
const MockTest = lazy(() => import('./pages/MockTest'))
const Progress = lazy(() => import('./pages/Progress'))
const Report = lazy(() => import('./pages/Report'))
const SessionReport = lazy(() => import('./pages/SessionReport'))
const Settings = lazy(() => import('./pages/Settings'))

const TITLES: [RegExp, string][] = [
  [/^\/$/, 'Home'],
  [/^\/practice/, 'Practice'],
  [/^\/mock-test/, 'Mock test'],
  [/^\/report/, 'Answer report'],
  [/^\/session/, 'Mock test report'],
  [/^\/progress/, 'Progress'],
  [/^\/history/, 'History'],
  [/^\/settings/, 'Settings'],
]

function useDocumentTitle() {
  const { pathname } = useLocation()
  useEffect(() => {
    const match = TITLES.find(([re]) => re.test(pathname))
    document.title = `${match ? match[1] : 'Page not found'} · AUGUS`
    window.scrollTo(0, 0)
  }, [pathname])
}

export default function App() {
  useDocumentTitle()
  return (
    <Suspense fallback={<Loading />}>
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="practice" element={<Practice />} />
        <Route path="practice/:part" element={<Practice />} />
        <Route path="mock-test" element={<MockTest />} />
        <Route path="report/:id" element={<Report />} />
        <Route path="session/:id" element={<SessionReport />} />
        <Route path="progress" element={<Progress />} />
        <Route path="history" element={<History />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
    </Suspense>
  )
}
