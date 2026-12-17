import { loadPrefs } from './settings'

export const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window

export function englishVoices(): SpeechSynthesisVoice[] {
  if (!ttsSupported) return []
  return window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith('en'))
}

/** Speak text in the examiner voice. Resolves when finished (or immediately if unsupported). */
export function speak(text: string): Promise<void> {
  return new Promise((resolve) => {
    if (!ttsSupported) return resolve()
    const prefs = loadPrefs()
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    const voices = englishVoices()
    utterance.voice =
      voices.find((v) => v.voiceURI === prefs.voiceURI) ??
      voices.find((v) => v.lang === 'en-GB') ??
      voices[0] ??
      null
    utterance.rate = prefs.rate
    utterance.onend = () => resolve()
    utterance.onerror = () => resolve()
    window.speechSynthesis.speak(utterance)
  })
}

export function stopSpeaking() {
  if (ttsSupported) window.speechSynthesis.cancel()
}
