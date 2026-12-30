/** Audio-related TypeScript types matching backend schemas */

export interface AudioSegment {
  start_time: number
  end_time: number
  frequency_hz: number
  confidence: number
  midi_note?: number
  note_name?: string
}

export interface OnsetInfo {
  time: number
  strength: number
}

export interface TranscriptionResult {
  segments: AudioSegment[]
  onsets: OnsetInfo[]
  estimated_tempo_bpm: number
  estimated_time_signature: string
  estimated_key_signature?: string
  duration_seconds: number
  sample_rate: number
  engine_used: string
}

export interface AudioUploadResponse {
  job_id: string
  upload_url: string
  expires_in: number
  max_duration_seconds: number
  supported_formats: string[]
}

export interface LiveTranscriptionConfig {
  sample_rate: number
  chunk_duration_ms: number
  crepe_capacity: 'tiny' | 'small' | 'medium' | 'large'
  confidence_threshold: number
  onset_threshold: number
  min_note_duration_ms: number
}

export interface LiveTranscriptionChunk {
  timestamp: number
  frequency_hz?: number
  confidence: number
  note_name?: string
  midi_note?: number
  is_onset: boolean
}