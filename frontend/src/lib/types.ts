export type Criterion = 'fluency' | 'lexical' | 'grammar' | 'pronunciation'

export interface User {
  id: string
  email: string
  name: string
  role: 'learner' | 'admin'
  is_demo: boolean
  target_band: number
  allow_training_use: boolean
  created_at: string
}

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
  confidence?: 'low' | 'medium' | 'high'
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
  // prosody
  pitch_mean_hz?: number
  pitch_range_st?: number
  pitch_variation_st?: number
  intensity_variation_db?: number
  monotone?: boolean
  pitch_contour?: { t: number; st: number | null }[]
  // pronunciation model
  pronunciation_score?: number | null
  pronunciation_model?: string | null
  word_clarity?: { index: number; word: string; confidence: number; level: 'good' | 'check' | 'unclear' }[]
  // coherence
  relevance_score?: number | null
  relevance?: 'on_topic' | 'partly_on_topic' | 'off_topic' | null
  cue_card_coverage?: { point: string; similarity: number; covered: boolean }[]
  linking_by_type?: Record<string, string[]>
  linking_types_used?: number
  linking_per_100_words?: number
  sentence_count?: number
  // grammar range
  structures?: { key: string; label: string; count: number }[]
  complex_types_used?: number
  missing_complex?: string[]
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
  has_audio?: boolean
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
  overall?: number | null
  cefr?: string | null
}

export interface SkillRow {
  skill: string
  label: string
  criterion: Criterion
  description: string
  mastery: number | null
  mastered: boolean
}

export interface Progress {
  series: ({ id: string; created_at: string; part: number; speech_rate_wpm: number; fillers_per_min: number; long_pause_count: number; lexical_diversity_mtld: number; overall: number | null } & Record<Criterion, number | null>)[]
  totals: { answers: number; minutes_spoken: number; practice_days: number; streak_days: number; retries: number; retries_passed: number }
  recurring_errors: { error_type: string; count: number }[]
  recurring_window: number
  level: { band: number | null; cefr: string | null; target_band: number }
  skills: SkillRow[]
  topics: { topic: string; answers: number }[]
}

export interface Drill {
  skill: string
  label: string
  title: string
  steps: string[]
  kind: 'speak' | 'shadow' | 'part2' | 'review' | 'words'
  mastery: number
  text?: string
  words?: string[]
  question?: Question
}

export interface CoachPlan {
  date: string
  focus: string[]
  steps: (
    | { key: 'warmup'; title: string; minutes: number; questions: Question[] }
    | { key: 'long_turn'; title: string; minutes: number; question: Question }
    | { key: 'drills'; title: string; minutes: number; drills: Drill[] }
    | { key: 'review'; title: string; minutes: number; due_cards: number }
  )[]
  skills: SkillRow[]
}

export interface ReviewCardItem {
  id: string
  kind: 'grammar' | 'vocabulary' | 'pronunciation'
  front: string
  back: string
  note: string
  skill: string
  reviews: number
}

export interface ReviewDue {
  cards: ReviewCardItem[]
  total_cards: number
}

export interface MockStep {
  part: 1 | 2 | 3
  question_id: string
  text: string
  topic: string
  bullets: string[]
  probe: boolean
  prep_s: number
  max_s: number
}

export interface MockView {
  session_id: string
  finished: boolean
  script: string
  step: MockStep | null
  question: Question | null
  progress: { index: number; total: number; part: number | null }
  attempt?: AttemptSummary
}

export interface Health {
  status: string
  version: string
  speech_model: { name: string; loaded: boolean; error: string | null }
  feedback: { enabled: boolean; model: string | null }
  pronunciation_model: string | null
  embeddings: boolean
  registration: boolean
  demo: boolean
}
