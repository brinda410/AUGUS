import { useCallback, useEffect, useState } from 'react'

export interface Prefs {
  name: string
  readAloud: boolean
  showQuestionText: boolean
  voiceURI: string
  rate: number
}

const DEFAULTS: Prefs = { name: '', readAloud: true, showQuestionText: true, voiceURI: '', rate: 0.95 }
const KEY = 'augus.prefs.v1'
const EVENT = 'augus-prefs'

export function loadPrefs(): Prefs {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? { ...DEFAULTS, ...JSON.parse(raw) } : DEFAULTS
  } catch {
    return DEFAULTS
  }
}

export function usePrefs(): [Prefs, (patch: Partial<Prefs>) => void] {
  const [prefs, setPrefs] = useState<Prefs>(loadPrefs)

  useEffect(() => {
    const sync = () => setPrefs(loadPrefs())
    window.addEventListener(EVENT, sync)
    return () => window.removeEventListener(EVENT, sync)
  }, [])

  const update = useCallback((patch: Partial<Prefs>) => {
    const next = { ...loadPrefs(), ...patch }
    try {
      localStorage.setItem(KEY, JSON.stringify(next))
    } catch {
      /* storage unavailable: keep in memory only */
    }
    setPrefs(next)
    window.dispatchEvent(new Event(EVENT))
  }, [])

  return [prefs, update]
}
