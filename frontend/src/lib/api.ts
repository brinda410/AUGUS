import type {
  Attempt, AttemptSummary, CoachPlan, DictionaryEntry, Health, MockView, PassageList, Progress, Question, ReadingAttempt, ReadingSummary,
  DeleteRecordings, LearningPath, Passage, RetryResult, ReviewDue, SentenceCheck, SessionReport, StorageUsage, User, WordEntry, WordStats, WordsToday,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** Fired when the server says the session has ended, so the app can show the sign-in page. */
export const UNAUTHORISED_EVENT = 'augus:unauthorised'

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)augus_csrf=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : ''
}

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? 'GET').toUpperCase()
  const headers = new Headers(init.headers)
  if (UNSAFE.has(method)) headers.set('X-CSRF-Token', csrfToken())
  let res: Response
  try {
    res = await fetch(`/api${path}`, { ...init, headers, credentials: 'same-origin' })
  } catch {
    throw new ApiError("Can't reach the AUGUS server. Check that the backend is running on port 8000.", 0)
  }
  if (!res.ok) {
    let message = `Request failed (${res.status}).`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = String(body.detail[0].msg).replace(/^Value error, /, '')
    } catch {
      /* body was not JSON */
    }
    if (res.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event(UNAUTHORISED_EVENT))
    throw new ApiError(message, res.status)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
})

function extensionFor(blob: Blob) {
  if (blob.type.includes('mp4')) return 'm4a'
  if (blob.type.includes('ogg')) return 'ogg'
  return 'webm'
}

function audioForm(audio: Blob, fields: Record<string, string | undefined> = {}) {
  const form = new FormData()
  form.append('audio', audio, `answer.${extensionFor(audio)}`)
  for (const [k, v] of Object.entries(fields)) if (v) form.append(k, v)
  return form
}

type AuthResult = { user: User; csrf_token: string }

export const api = {
  health: () => request<Health>('/health'),

  // Accounts
  me: () => request<{ user: User | null }>('/auth/me'),
  register: (email: string, name: string, password: string) => request<AuthResult>('/auth/register', json('POST', { email, name, password })),
  login: (email: string, password: string) => request<AuthResult>('/auth/login', json('POST', { email, password })),
  demo: () => request<AuthResult>('/auth/demo', { method: 'POST' }),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
  changePassword: (current_password: string, new_password: string) => request<void>('/auth/password', json('POST', { current_password, new_password })),
  updateProfile: (body: Partial<Pick<User, 'name' | 'target_band' | 'allow_training_use'>>) => request<User>('/me', json('PATCH', body)),
  exportUrl: '/api/me/export',
  deleteAccount: (password: string) => request<void>('/me', json('DELETE', { password })),

  // Questions and answers
  questions: (params: { part?: number; follow_up_of?: string } = {}) => {
    const q = new URLSearchParams()
    if (params.part) q.set('part', String(params.part))
    if (params.follow_up_of) q.set('follow_up_of', params.follow_up_of)
    return request<Question[]>(`/questions?${q}`)
  },
  session: (id: string) => request<SessionReport>(`/sessions/${encodeURIComponent(id)}`),
  submitAttempt: (audio: Blob, questionId: string, sessionId?: string) =>
    request<Attempt>('/attempts', { method: 'POST', body: audioForm(audio, { question_id: questionId, session_id: sessionId }) }),
  attempts: (limit = 50) => request<AttemptSummary[]>(`/attempts?limit=${limit}`),
  attempt: (id: string) => request<Attempt>(`/attempts/${encodeURIComponent(id)}`),
  audioUrl: (id: string) => `/api/attempts/${encodeURIComponent(id)}/audio`,
  deleteAttempt: (id: string) => request<void>(`/attempts/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  retry: (id: string, audio: Blob, target: string, mustInclude?: string) =>
    request<RetryResult>(`/attempts/${encodeURIComponent(id)}/retry`, { method: 'POST', body: audioForm(audio, { target, must_include: mustInclude }) }),

  // Examiner agent (mock test)
  startMock: () => request<MockView>('/mock', { method: 'POST' }),
  mockAnswer: (sessionId: string, audio: Blob) =>
    request<MockView>(`/mock/${encodeURIComponent(sessionId)}/answer`, { method: 'POST', body: audioForm(audio) }),
  mockSkip: (sessionId: string) => request<MockView>(`/mock/${encodeURIComponent(sessionId)}/skip`, { method: 'POST' }),

  // Reading aloud
  passages: () => request<PassageList>('/reading/passages'),
  submitReading: (audio: Blob, passageId: string) =>
    request<ReadingAttempt>('/reading/attempts', { method: 'POST', body: audioForm(audio, { passage_id: passageId }) }),
  readings: (passageId?: string, limit = 50) =>
    request<ReadingSummary[]>(`/reading/attempts?limit=${limit}${passageId ? `&passage_id=${encodeURIComponent(passageId)}` : ''}`),
  reading: (id: string) => request<ReadingAttempt>(`/reading/attempts/${encodeURIComponent(id)}`),
  readingAudioUrl: (id: string) => `/api/reading/attempts/${encodeURIComponent(id)}/audio`,
  writePassage: (prompt: string, level?: string, useMyWords = true) =>
    request<Passage>('/reading/generate', json('POST', { request: prompt, level: level || null, use_my_words: useMyWords })),
  deletePassage: (id: string) => request<void>(`/reading/passages/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  deleteReading: (id: string) => request<void>(`/reading/attempts/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // Daily words
  wordsToday: () => request<WordsToday>('/words/today'),
  moreWords: () => request<WordsToday>('/words/more', { method: 'POST' }),
  practiseWord: (word: string, sentence: string) =>
    request<{ check: SentenceCheck; word: WordEntry; stats: WordStats }>(`/words/${encodeURIComponent(word)}/practice`, json('POST', { sentence })),
  learntWords: () => request<WordEntry[]>('/words/learnt'),
  lookup: (q: string) => request<DictionaryEntry>(`/words/lookup?q=${encodeURIComponent(q)}`),
  addWord: (word: string) => request<WordEntry>(`/words/${encodeURIComponent(word)}/add`, { method: 'POST' }),

  // Recordings storage
  storage: () => request<StorageUsage>('/recordings/usage'),
  deleteRecordings: (body: DeleteRecordings) => request<{ speaking: number; reading: number; bytes_freed: number }>('/recordings/delete', json('POST', body)),

  learningPath: () => request<LearningPath>('/path'),

  // Learner model
  progress: () => request<Progress>('/progress'),
  coachPlan: () => request<CoachPlan>('/coach/plan'),
  reviewDue: () => request<ReviewDue>('/review/due'),
  gradeCard: (id: string, rating: 1 | 2 | 3 | 4) => request<{ due: string }>(`/review/${encodeURIComponent(id)}`, json('POST', { rating })),

  deleteAll: () => request<void>('/data', { method: 'DELETE' }),
}
