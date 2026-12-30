/** Job-related TypeScript types matching backend schemas */

export type JobType = 'image' | 'audio' | 'hybrid'
export type JobStatus = 'pending' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled'

export interface ImageProcessingOptions {
  do_deskew?: boolean
  do_torn?: boolean
  do_blurry?: boolean
  dpi?: number
  min_width?: number
  engine_choice?: 'auto' | 'oemer' | 'audiveris'
  override_key?: string | null
  override_time?: string | null
  transpose_semitones?: number
  mark_cutoffs?: boolean
  title?: string
  composer?: string
}

export interface AudioProcessingOptions {
  engine?: 'crepe' | 'basic-pitch' | 'auto'
  crepe_capacity?: 'tiny' | 'small' | 'medium' | 'large'
  onset_threshold?: number
  min_note_duration_ms?: number
  quantize_rhythm?: boolean
  tempo_hint_bpm?: number | null
  time_signature_hint?: string | null
  key_signature_hint?: string | null
  transpose_semitones?: number
  title?: string
  composer?: string
}

export interface HybridProcessingOptions {
  image_options: ImageProcessingOptions
  audio_options: AudioProcessingOptions
  fusion_strategy?: 'best' | 'merge' | 'image-primary' | 'audio-primary'
}

export interface JobCreate {
  job_type: JobType
  options: Record<string, unknown>
}

export interface JobResponse {
  id: string
  job_type: JobType
  status: JobStatus
  original_filename: string
  progress: number
  current_step: string | null
  page_count: number | null
  duration_seconds: number | null
  created_at: string
  completed_at: string | null
  error_message: string | null
}

export interface JobDetail extends JobResponse {
  options: Record<string, unknown>
  original_file_size: number
  original_content_type: string
  steps_completed: string[]
  logs: string[]
  output_pdf_url: string | null
  output_xml_url: string | null
  omr_engine_used: string | null
  audio_engine_used: string | null
}

export interface JobProgressUpdate {
  job_id: string
  status: JobStatus
  progress: number
  current_step: string | null
  steps_completed: string[]
  logs: string[]
  error_message: string | null
}

export interface JobCancelRequest {
  job_id: string
}

export interface JobListParams {
  status?: JobStatus
  job_type?: JobType
  limit?: number
  offset?: number
  sort_by?: 'created_at' | 'updated_at' | 'completed_at'
  sort_order?: 'asc' | 'desc'
}

export interface JobListResponse {
  items: JobResponse[]
  total: number
  limit: number
  offset: number
}