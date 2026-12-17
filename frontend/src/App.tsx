import { lazy, Suspense, useEffect } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import { RequireAuth } from './lib/auth'
import Home from './pages/Home'
import NotFound from './pages/NotFound'
import Practice from './pages/Practice'

const Auth = lazy(() => import('./pages/Auth'))
const Coach = lazy(() => import('./pages/Coach'))
const History = lazy(() => import('./pages/History'))
const Landing = lazy(() => import('./pages/Landing'))
const MockTest = lazy(() => import('./pages/MockTest'))
const PathPage = lazy(() => import('./pages/Path'))
const ReadingHome = lazy(() => import('./pages/Reading').then((m) => ({ default: m.ReadingHome })))
const ReadPassage = lazy(() => import('./pages/Reading').then((m) => ({ default: m.ReadPassage })))
const ReadingResult = lazy(() => import('./pages/Reading').then((m) => ({ default: m.ReadingResult })))
const Words = lazy(() => import('./pages/Words'))
const Dictionary = lazy(() => import('./pages/Dictionary'))
const Progress = lazy(() => import('./pages/Progress'))
const Report = lazy(() => import('./pages/Report'))
const Review = lazy(() => import('./pages/Review'))
const SessionReport = lazy(() => import('./pages/SessionReport'))
const Settings = lazy(() => import('./pages/Settings'))

const TITLES: [RegExp, string][] = [
  [/^\/$/, 'Home'],
  [/^\/welcome/, 'Spoken English and IELTS Speaking coach'],
  [/^\/login/, 'Sign in'],
  [/^\/register/, 'Create account'],
  [/^\/coach/, 'Coach'],
  [/^\/path/, 'My path'],
  [/^\/reading/, 'Reading aloud'],
  [/^\/words/, 'Daily words'],
  [/^\/dictionary/, 'Dictionary'],
  [/^\/review/, 'Review'],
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
        <Route path="welcome" element={<Landing />} />
        <Route path="login" element={<Auth mode="login" />} />
        <Route path="register" element={<Auth mode="register" />} />
        <Route
          element={
            <RequireAuth>
              <Layout />
            </RequireAuth>
          }
        >
          <Route index element={<Home />} />
          <Route path="coach" element={<Coach />} />
          <Route path="path" element={<PathPage />} />
          <Route path="reading" element={<ReadingHome />} />
          <Route path="reading/:id" element={<ReadPassage />} />
          <Route path="reading/result/:id" element={<ReadingResult />} />
          <Route path="words" element={<Words />} />
          <Route path="dictionary" element={<Dictionary />} />
          <Route path="review" element={<Review />} />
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
