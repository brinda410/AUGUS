import { useCallback, useEffect, useRef, useState } from 'react'

export type RecorderState = 'idle' | 'requesting' | 'recording' | 'error'

const MIME_TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']

function pickMime() {
  if (typeof MediaRecorder === 'undefined') return undefined
  return MIME_TYPES.find((t) => MediaRecorder.isTypeSupported(t))
}

/** Microphone recording with a live input level (0–1) for the visualiser. */
export function useRecorder() {
  const [state, setState] = useState<RecorderState>('idle')
  const [error, setError] = useState<string | null>(null)
  const [level, setLevel] = useState(0)
  const [elapsed, setElapsed] = useState(0)

  const recorderRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const ctxRef = useRef<AudioContext | null>(null)
  const rafRef = useRef<number>(0)
  const startedRef = useRef(0)
  const stopResolveRef = useRef<((blob: Blob) => void) | null>(null)

  const cleanup = useCallback(() => {
    cancelAnimationFrame(rafRef.current)
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    ctxRef.current?.close().catch(() => undefined)
    ctxRef.current = null
    setLevel(0)
  }, [])

  useEffect(() => cleanup, [cleanup])

  const start = useCallback(async () => {
    setError(null)
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setState('error')
      setError('This browser cannot record audio. Use a recent version of Chrome, Edge, Firefox or Safari.')
      return false
    }
    setState('requesting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      streamRef.current = stream

      const ctx = new AudioContext()
      ctxRef.current = ctx
      const source = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 1024
      source.connect(analyser)
      const buffer = new Float32Array(analyser.fftSize)
      const tick = () => {
        analyser.getFloatTimeDomainData(buffer)
        let sum = 0
        for (const v of buffer) sum += v * v
        const rms = Math.sqrt(sum / buffer.length)
        setLevel(Math.min(1, rms * 6))
        setElapsed((performance.now() - startedRef.current) / 1000)
        rafRef.current = requestAnimationFrame(tick)
      }

      const mimeType = pickMime()
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
      chunksRef.current = []
      recorder.ondataavailable = (e) => e.data.size && chunksRef.current.push(e.data)
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' })
        cleanup()
        setState('idle')
        stopResolveRef.current?.(blob)
        stopResolveRef.current = null
      }
      recorderRef.current = recorder
      recorder.start(250)
      startedRef.current = performance.now()
      setElapsed(0)
      setState('recording')
      tick()
      return true
    } catch (e) {
      cleanup()
      setState('error')
      const name = e instanceof DOMException ? e.name : ''
      setError(
        name === 'NotAllowedError'
          ? 'Microphone access was blocked. Allow it in your browser’s site settings, then try again.'
          : name === 'NotFoundError'
            ? 'No microphone was found. Connect one and try again.'
            : 'Could not start the microphone. Try again.',
      )
      return false
    }
  }, [cleanup])

  const stop = useCallback(
    () =>
      new Promise<Blob>((resolve) => {
        const recorder = recorderRef.current
        if (!recorder || recorder.state === 'inactive') {
          resolve(new Blob())
          return
        }
        stopResolveRef.current = resolve
        recorder.stop()
      }),
    [],
  )

  return { state, error, level, elapsed, start, stop }
}
