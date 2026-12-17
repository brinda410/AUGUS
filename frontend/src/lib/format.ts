import type { Criterion } from './types'

export const CRITERIA: { key: Criterion; label: string; short: string; icon: string }[] = [
  { key: 'fluency', label: 'Fluency and coherence', short: 'Fluency', icon: 'bi-wind' },
  { key: 'lexical', label: 'Lexical resource', short: 'Vocabulary', icon: 'bi-book' },
  { key: 'grammar', label: 'Grammatical range and accuracy', short: 'Grammar', icon: 'bi-diagram-3' },
  { key: 'pronunciation', label: 'Pronunciation', short: 'Pronunciation', icon: 'bi-soundwave' },
]

export const CRITERION_FILL: Record<Criterion, string> = {
  fluency: '#14B8A6',
  lexical: '#8B5CF6',
  grammar: '#F59E0B',
  pronunciation: '#F43F5E',
}

export const PART_LABEL: Record<number, string> = {
  1: 'Part 1 · Interview',
  2: 'Part 2 · Long turn',
  3: 'Part 3 · Discussion',
}

const ERROR_LABELS: Record<string, string> = {
  verb_tense: 'Verb tense',
  subject_verb_agreement: 'Subject–verb agreement',
  article: 'Articles (a, an, the)',
  preposition: 'Prepositions',
  plural: 'Plurals',
  word_order: 'Word order',
  word_form: 'Word form',
  pronoun: 'Pronouns',
  missing_word: 'Missing word',
  extra_word: 'Extra word',
  conditional: 'Conditionals',
  other: 'Other',
}

export const errorLabel = (key: string) => ERROR_LABELS[key] ?? key

export const band = (value: number | null | undefined) => (value == null ? '–' : value.toFixed(1))

export function clock(seconds: number) {
  const s = Math.max(0, Math.round(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export function when(iso: string) {
  const d = new Date(iso)
  return d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function shortDate(iso: string) {
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
}
