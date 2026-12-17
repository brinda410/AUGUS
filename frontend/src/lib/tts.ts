import { loadPrefs } from './settings'

export const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window

const isBritish = (v: SpeechSynthesisVoice) => v.lang.replace('_', '-').toLowerCase() === 'en-gb'

/** English voices, British ones first: AUGUS models British English throughout. */
export function englishVoices(): SpeechSynthesisVoice[] {
  if (!ttsSupported) return []
  const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith('en'))
  return [...voices.filter(isBritish), ...voices.filter((v) => !isBritish(v))]
}

export function britishVoiceAvailable(): boolean {
  return englishVoices().some(isBritish)
}

function pickVoice(britishOnly: boolean): SpeechSynthesisVoice | null {
  const voices = englishVoices()
  const chosen = voices.find((v) => v.voiceURI === loadPrefs().voiceURI)
  if (chosen && (!britishOnly || isBritish(chosen))) return chosen
  return voices.find(isBritish) ?? voices[0] ?? null
}

/**
 * Speak text in a British voice (the learner's chosen voice if it is British).
 * Resolves when finished, or immediately if speech is unsupported.
 */
export function speak(text: string, opts: { rate?: number; britishOnly?: boolean } = {}): Promise<void> {
  return new Promise((resolve) => {
    if (!ttsSupported) return resolve()
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.voice = pickVoice(opts.britishOnly ?? true)
    utterance.lang = 'en-GB'
    utterance.rate = opts.rate ?? loadPrefs().rate
    utterance.onend = () => resolve()
    utterance.onerror = () => resolve()
    window.speechSynthesis.speak(utterance)
  })
}

export function stopSpeaking() {
  if (ttsSupported) window.speechSynthesis.cancel()
}
