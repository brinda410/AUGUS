import type { Attempt, AttemptSummary, Health, Progress, Question, RetryResult, SessionReport } from './types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, init)
  } catch {
    throw new ApiError("Can't reach the AUGUS server. Check that the backend is running on port 8000.", 0)
  }
  if (!res.ok) {
    let message = `Request failed (${res.status}).`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(message, res.status)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

function extensionFor(blob: Blob) {
  if (blob.type.includes('mp4')) return 'm4a'
  if (blob.type.includes('ogg')) return 'ogg'
  return 'webm'
}

export const api = {
  health: () => request<Health>('/health'),
  questions: (params: { part?: number; follow_up_of?: string } = {}) => {
    const q = new URLSearchParams()
    if (params.part) q.set('part', String(params.part))
    if (params.follow_up_of) q.set('follow_up_of', params.follow_up_of)
    return request<Question[]>(`/questions?${q}`)
  },
  createSession: (kind: 'mock' | 'daily') =>
    request<{ id: string }>('/sessions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind }),
    }),
  session: (id: string) => request<SessionReport>(`/sessions/${encodeURIComponent(id)}`),
  submitAttempt: (audio: Blob, questionId: string, sessionId?: string) => {
    const form = new FormData()
    form.append('audio', audio, `answer.${extensionFor(audio)}`)
    form.append('question_id', questionId)
    if (sessionId) form.append('session_id', sessionId)
    return request<Attempt>('/attempts', { method: 'POST', body: form })
  },
  attempts: (limit = 50) => request<AttemptSummary[]>(`/attempts?limit=${limit}`),
  attempt: (id: string) => request<Attempt>(`/attempts/${encodeURIComponent(id)}`),
  audioUrl: (id: string) => `/api/attempts/${encodeURIComponent(id)}/audio`,
  deleteAttempt: (id: string) => request<void>(`/attempts/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  retry: (id: string, audio: Blob, target: string, mustInclude?: string) => {
    const form = new FormData()
    form.append('audio', audio, `retry.${extensionFor(audio)}`)
    form.append('target', target)
    if (mustInclude) form.append('must_include', mustInclude)
    return request<RetryResult>(`/attempts/${encodeURIComponent(id)}/retry`, { method: 'POST', body: form })
  },
  progress: () => request<Progress>('/progress'),
  deleteAll: () => request<void>('/data', { method: 'DELETE' }),
}
