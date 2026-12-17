export type Criterion = 'fluency' | 'lexical' | 'grammar' | 'pronunciation'

export interface Question {
  id: string
  part: 1 | 2 | 3
  topic: string
  text: string
  bullets: string[]
  follow_up_of: string | null
}

export interface BandRange {
  low: number
  high: number
  mid: number
  basis?: string[]
}

export interface Bands {
  version: string
  calibrated: boolean
  reason?: string
  fluency: BandRange | null
  lexical: BandRange | null
  grammar: BandRange | null
  pronunciation: BandRange | null
  overall: BandRange | null
}

export interface WordTiming {
  text: string
  start: number
  end: number
  probability: number
}

export interface Pause {
  after_index: number
  start: number
  duration: number
}

export interface Metrics {
  word_count: number
  speaking_time_s: number
  start_delay_s: number
  speech_rate_wpm: number
  articulation_rate_wpm: number
  pause_count: number
  long_pause_count: number
  mean_pause_s: number
  pauses_per_min: number
  mean_length_of_run: number
  filler_count: number
  fillers_per_min: number
  repetition_count: number
  pauses: Pause[]
  lexical_diversity_mtld: number
  unique_words: number
  less_common_words: string[]
  less_common_share: number
  mean_word_confidence: number
  unclear_share: number
  unclear_words: string[]
  dropped_unverified_feedback: number
  timings: Record<string, number>
}

export interface GrammarIssue {
  quote: string
  correction: string
  corrected_sentence: string
  error_type: string
  explanation: string
}

export interface Feedback {
  grammar: GrammarIssue[]
  vocabulary: { quote: string; better: string; why: string }[]
  coherence: { relevance: 'on_topic' | 'partly_on_topic' | 'off_topic'; linking_words_used: string[]; notes: string[] }
  rewrite: string
  rewrite_changes: { original: string; improved: string; criterion: Criterion; why: string }[]
  tips: { criterion: Criterion; tip: string }[]
}

export interface AttemptSummary {
  id: string
  session_id: string | null
  created_at: string
  part: number
  question_text: string
  duration_s: number
  word_count: number
  bands: Partial<Record<Criterion | 'overall', number | null>>
  feedback_status: 'ok' | 'disabled' | 'failed' | 'too_short'
}

export interface Attempt extends Omit<AttemptSummary, 'bands'> {
  question: Question | null
  transcript: string
  words: WordTiming[]
  metrics: Metrics
  bands: Bands
  feedback: Feedback | null
}

export interface RetryResult {
  heard: string
  match: number
  fix_present: boolean
  passed: boolean
  diff: { word: string; status: 'ok' | 'missing' | 'extra' }[]
}

export interface SessionReport {
  id: string
  kind: string
  created_at: string
  attempts: AttemptSummary[]
  bands: Record<Criterion, number | null>
}

export interface Progress {
  series: ({ id: string; created_at: string; part: number; speech_rate_wpm: number; fillers_per_min: number; long_pause_count: number; lexical_diversity_mtld: number } & Record<Criterion, number | null>)[]
  totals: { answers: number; minutes_spoken: number; practice_days: number; streak_days: number; retries: number; retries_passed: number }
  recurring_errors: { error_type: string; count: number }[]
  recurring_window: number
}

export interface Health {
  status: string
  speech_model: { name: string; loaded: boolean; error: string | null }
  feedback: { enabled: boolean; model: string | null }
}
