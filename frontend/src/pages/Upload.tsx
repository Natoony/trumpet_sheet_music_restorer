import { useState, useCallback } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Music, Upload, Mic, Camera, Settings, ChevronLeft, ChevronRight, X, Shield, Sparkles, ChevronDown } from 'lucide-react'
import { Header, Footer } from '../components/layout'
import { Button, Input, Select, Checkbox, Card } from '../components/ui'
import { Dropzone, CameraInput, MicInput } from '../components/upload'
import { ProgressRing } from '../components/job'
import { useCreateJob } from '../hooks'
import { api, type JobDetail } from '../lib/api'
import { cn, formatFileSize } from '../lib/utils'
import { useJobStore } from '../store'

type InputMode = 'file' | 'camera' | 'microphone'
type JobType = 'image' | 'audio'

const KEY_OPTIONS = [
  { value: 'auto', label: 'Auto-detect' },
  { value: 'C', label: 'C' }, { value: 'G', label: 'G' }, { value: 'D', label: 'D' }, { value: 'A', label: 'A' },
  { value: 'E', label: 'E' }, { value: 'B', label: 'B' }, { value: 'F#', label: 'F#' },
  { value: 'F', label: 'F' }, { value: 'Bb', label: 'Bb' }, { value: 'Eb', label: 'Eb' },
  { value: 'Ab', label: 'Ab' }, { value: 'Db', label: 'Db' }, { value: 'Gb', label: 'Gb' },
  { value: 'Am', label: 'Am' }, { value: 'Em', label: 'Em' }, { value: 'Bm', label: 'Bm' },
  { value: 'F#m', label: 'F#m' }, { value: 'C#m', label: 'C#m' },
  { value: 'Dm', label: 'Dm' }, { value: 'Gm', label: 'Gm' }, { value: 'Cm', label: 'Cm' },
  { value: 'Fm', label: 'Fm' }, { value: 'Bbm', label: 'Bbm' },
]

const TIME_OPTIONS = [
  { value: 'auto', label: 'Auto-detect' },
  { value: '4/4', label: '4/4' }, { value: '3/4', label: '3/4' }, { value: '2/4', label: '2/4' },
  { value: '6/8', label: '6/8' }, { value: '2/2', label: '2/2' }, { value: '3/8', label: '3/8' },
  { value: '12/8', label: '12/8' }, { value: '5/4', label: '5/4' }, { value: '7/8', label: '7/8' },
]

const ENGINE_OPTIONS = [
  { value: 'auto', label: 'Auto (recommended)' },
  { value: 'oemer', label: 'Oemer (deep learning)' },
  { value: 'audiveris', label: 'Audiveris (traditional)' },
]

const AUDIO_ENGINE_OPTIONS = [
  { value: 'crepe', label: 'CREPE (monophonic, fast)' },
  { value: 'basic-pitch', label: 'Basic Pitch (polyphonic)' },
  { value: 'auto', label: 'Auto (recommended)' },
]

// Accordion component for collapsible sections
function Accordion({ title, children, defaultOpen = false, icon }: { title: string; children: React.ReactNode; defaultOpen?: boolean; icon?: React.ReactNode }) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className="accordion-item">
      <button
        className="accordion-trigger"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
      >
        <div className="flex items-center gap-3">
          {icon && <span className="w-5 h-5 text-ink-muted">{icon}</span>}
          <span className="font-semibold text-ink">{title}</span>
        </div>
        <ChevronDown className={`w-5 h-5 text-ink-muted transition-transform duration-200 ${open ? 'rotate-180' : ''}`} />
      </button>
      <div className="accordion-content" style={{ display: open ? 'block' : 'none' }}>
        {children}
      </div>
    </div>
  )
}

// Tabs for Image/Audio settings
function SettingsTabs({ activeTab, onTabChange, children }: { activeTab: string; onTabChange: (tab: string) => void; children: React.ReactNode }) {
  return (
    <div className="space-y-4">
      <div className="tabs-list" role="tablist">
        {['image', 'audio'].map((tab) => (
          <button
            key={tab}
            role="tab"
            aria-selected={activeTab === tab}
            onClick={() => onTabChange(tab)}
            className={`tab-trigger ${activeTab === tab ? 'data-[state=active]' : ''}`}
          >
            {tab === 'image' ? <Upload className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
            <span>{tab === 'image' ? 'Image Settings' : 'Audio Settings'}</span>
          </button>
        ))}
      </div>
      <div className="tab-content animate-fade-in">
        {children}
      </div>
    </div>
  )
}

export function UploadPage() {
  const navigate = useNavigate()
  const { addJobToHistory } = useJobStore()
  const createJob = useCreateJob()

  const [inputMode, setInputMode] = useState<InputMode>('file')
  const [selectedFiles, setSelectedFiles] = useState<File[]>([])
  const [cameraFile, setCameraFile] = useState<File | null>(null)
  const [audioFile, setAudioFile] = useState<File | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submittedJobId, setSubmittedJobId] = useState<string | null>(null)
  const [settingsTab, setSettingsTab] = useState<'image' | 'audio'>('image')
  const [showAdvanced, setShowAdvanced] = useState(false)

  // Options state - defaults only for most-used options
  const [options, setOptions] = useState({
    // Image options
    do_deskew: true,
    do_torn: true,
    do_blurry: true,
    dpi: 400,
    min_width: 2400,
    engine_choice: 'auto',
    thorough: true,
    // Audio options
    audio_engine: 'crepe',
    crepe_capacity: 'tiny',
    onset_threshold: 0.3,
    min_note_duration_ms: 50,
    quantize_rhythm: true,
    // Shared
    override_key: 'auto',
    override_time: 'auto',
    transpose_semitones: 0,
    mark_cutoffs: false,
    title: '',
    composer: '',
  })

  const currentJob = useJobStore((s) => s.currentJob)
  const progress = useJobProgress(submittedJobId || '')

  // Determine job type based on input mode
  const jobType: JobType = inputMode === 'microphone' ? 'audio' : 'image'

  const handleSubmit = useCallback(async () => {
    if (isSubmitting) return

    let file: File | null = null
    if (inputMode === 'file' && selectedFiles.length > 0) {
      file = selectedFiles[0]
    } else if (inputMode === 'camera' && cameraFile) {
      file = cameraFile
    } else if (inputMode === 'microphone' && audioFile) {
      file = audioFile
    }

    if (!file) {
      alert('Please select or capture a file first')
      return
    }

    setIsSubmitting(true)

    try {
      // Build options object based on job type
      const jobOptions: Record<string, unknown> = {
        override_key: options.override_key === 'auto' ? null : options.override_key,
        override_time: options.override_time === 'auto' ? null : options.override_time,
        transpose_semitones: options.transpose_semitones,
        mark_cutoffs: options.mark_cutoffs,
        thorough: options.thorough,
        title: options.title || undefined,
        composer: options.composer || undefined,
      }

      if (jobType === 'image') {
        Object.assign(jobOptions, {
          do_deskew: options.do_deskew,
          do_torn: options.do_torn,
          do_blurry: options.do_blurry,
          dpi: options.dpi,
          min_width: options.min_width,
          engine_choice: options.engine_choice,
        })
      } else {
        Object.assign(jobOptions, {
          engine: options.audio_engine,
          crepe_capacity: options.crepe_capacity,
          onset_threshold: options.onset_threshold,
          min_note_duration_ms: options.min_note_duration_ms,
          quantize_rhythm: options.quantize_rhythm,
        })
      }

      const formData = new FormData()
      formData.append('job_type', jobType)
      formData.append('options', JSON.stringify(jobOptions))
      formData.append('file', file)

      const newJob = await createJob.mutateAsync(formData)
      setSubmittedJobId(newJob.id)
      addJobToHistory(newJob)
      navigate(`/job/${newJob.id}`)
    } catch (error) {
      console.error('Job creation failed:', error)
      alert('Failed to start restoration. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }, [inputMode, selectedFiles, cameraFile, audioFile, options, jobType, createJob, addJobToHistory, navigate])

  const hasInput = selectedFiles.length > 0 || cameraFile || audioFile

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      <Header />

      <main className="flex-1">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8">
          {/* Progress Header */}
          {submittedJobId && (
            <div className="mb-8 animate-slide-down" role="status" aria-live="polite">
              <Card variant="elevated" className="bg-brass/5 border-brass/20">
                <CardContent className="p-4">
                  <div className="flex items-center gap-4">
                    <ProgressRing
                      progress={progress?.progress || 0}
                      size={56}
                      strokeWidth={5}
                      status={progress?.status === 'failed' ? 'failed' : progress?.status === 'completed' ? 'completed' : 'processing'}
                    />
                    <div className="flex-1">
                      <p className="font-semibold text-ink">
                        {progress?.status === 'completed' ? 'Restoration complete!' :
                         progress?.status === 'failed' ? 'Restoration failed' :
                         `Processing: ${progress?.current_step || 'Starting...'}`}
                      </p>
                      <Progress value={progress?.progress || 0} size="sm" className="mt-1" />
                    </div>
                    <Button variant="ghost" size="sm" onClick={() => navigate(`/job/${submittedJobId}`)}>
                      View Details
                    </Button>
                  </div>
                  {progress?.status === 'completed' && (
                    <div className="mt-3 flex gap-2">
                      <Button size="sm" onClick={() => navigate(`/job/${submittedJobId}`)}>
                        <Music className="w-4 h-4" />
                        Download PDF
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => navigate(`/job/${submittedJobId}`)}>
                        View in Library
                      </Button>
                    </div>
                  )}
                  {progress?.status === 'failed' && progress?.error_message && (
                    <div className="mt-3 p-3 bg-error border border-error-border rounded-lg text-error-text text-sm">
                      {progress.error_message}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          )}

          <div className="grid lg:grid-cols-[1fr_380px] gap-8">
            {/* Main Content */}
            <div className="space-y-6">
              {/* Input Mode Tabs */}
              <div className="tabs-list" role="tablist">
                <button
                  role="tab"
                  aria-selected={inputMode === 'file'}
                  onClick={() => setInputMode('file')}
                  className={cn('tab-trigger', inputMode === 'file' && 'data-[state=active]')}
                >
                  <Upload className="w-4 h-4" />
                  <span>Upload File</span>
                </button>
                <button
                  role="tab"
                  aria-selected={inputMode === 'camera'}
                  onClick={() => setInputMode('camera')}
                  className={cn('tab-trigger', inputMode === 'camera' && 'data-[state=active]')}
                >
                  <Camera className="w-4 h-4" />
                  <span>Camera</span>
                </button>
                <button
                  role="tab"
                  aria-selected={inputMode === 'microphone'}
                  onClick={() => setInputMode('microphone')}
                  className={cn('tab-trigger', inputMode === 'microphone' && 'data-[state=active]')}
                >
                  <Mic className="w-4 h-4" />
                  <span>Microphone</span>
                </button>
              </div>

              {/* Input Components */}
              <Card variant="interactive" padding="none" className="overflow-hidden">
                {inputMode === 'file' && (
                  <Dropzone
                    onFilesSelect={setSelectedFiles}
                    accept="image"
                    maxFiles={1}
                    maxSizeMB={100}
                    className="p-8"
                  />
                )}

                {inputMode === 'camera' && (
                  <CameraInput
                    onPhotoCapture={setCameraFile}
                    className="p-4"
                  />
                )}

                {inputMode === 'microphone' && (
                  <MicInput
                    onAudioCapture={setAudioFile}
                    maxDurationSeconds={300}
                    className="p-6"
                  />
                )}
              </Card>

              {/* Selected File Preview */}
              {hasInput && (
                <Card variant="interactive">
                  <CardContent className="p-4">
                    <div className="flex items-center gap-4">
                      <div className="w-16 h-16 rounded-xl bg-sage flex items-center justify-center flex-shrink-0">
                        {jobType === 'audio' ? (
                          <Mic className="w-8 h-8 text-[#24382E]" />
                        ) : (
                          <Music className="w-8 h-8 text-[#24382E]" />
                        )}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="font-medium text-ink truncate">
                          {selectedFiles[0]?.name || cameraFile?.name || audioFile?.name || 'Recording'}
                        </p>
                        <p className="text-sm text-ink-muted">
                          {formatFileSize(selectedFiles[0]?.size || cameraFile?.size || audioFile?.size || 0)}
                          {' | '}
                          {jobType === 'audio' ? 'Audio Recording' : 'Image/PDF'}
                        </p>
                      </div>
                      <Button variant="ghost" size="icon-sm" onClick={() => {
                        setSelectedFiles([])
                        setCameraFile(null)
                        setAudioFile(null)
                      }} aria-label="Remove file">
                        <X className="w-4 h-4" />
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              )}

              {/* Options */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Settings className="w-5 h-5" />
                    Restoration Options
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  {/* Settings Tabs - only show when relevant */}
                  {(jobType === 'image' || jobType === 'audio') && (
                    <SettingsTabs activeTab={settingsTab} onTabChange={setSettingsTab}>
                      {/* Image Settings Tab */}
                      <div role="tabpanel" id="image-settings" aria-labelledby="image-tab" style={{ display: settingsTab === 'image' ? 'block' : 'none' }}>
                        <Accordion title="Clean-up" defaultOpen={true} icon={<Sparkles className="w-5 h-5" />}>
                          <div className="space-y-3">
                            {IMAGE_OPTIONS.map((opt) => (
                              <Checkbox
                                key={opt.key}
                                label={opt.label}
                                checked={options[opt.key as keyof typeof options] as boolean}
                                onCheckedChange={(checked: boolean) => setOptions((prev) => ({ ...prev, [opt.key]: checked }))}
                              />
                            ))}
                          </div>
                        </Accordion>

                        {/* Thorough mode */}
                        <div className="space-y-3">
                          <Checkbox
                            label="Thorough mode (more accurate, about twice as slow)"
                            checked={options.thorough}
                            onCheckedChange={(checked: boolean) => setOptions((prev) => ({ ...prev, thorough: checked }))}
                            description="Reads each page from two differently cleaned images and votes bar by bar."
                          />
                        </div>
                      </div>

                      {/* Audio Settings Tab */}
                      <div role="tabpanel" id="audio-settings" aria-labelledby="audio-tab" style={{ display: settingsTab === 'audio' ? 'block' : 'none' }}>
                        <Accordion title="Audio Transcription" defaultOpen={true} icon={<Mic className="w-5 h-5" />}>
                          <div className="space-y-4">
                            <Select
                              label="Engine"
                              value={options.audio_engine}
                              onValueChange={(v) => setOptions((prev) => ({ ...prev, audio_engine: v }))}
                              options={AUDIO_ENGINE_OPTIONS}
                            />
                            <Select
                              label="CREPE Model Size"
                              value={options.crepe_capacity}
                              onValueChange={(v) => setOptions((prev) => ({ ...prev, crepe_capacity: v }))}
                              options={[
                                { value: 'tiny', label: 'Tiny (fastest, ~15ms/frame)' },
                                { value: 'small', label: 'Small (balanced)' },
                                { value: 'medium', label: 'Medium (more accurate)' },
                                { value: 'large', label: 'Large (most accurate, slower)' },
                              ]}
                            />
                            <div className="space-y-2">
                              <div className="flex items-center justify-between">
                                <label className="form-label mb-0">Onset Threshold</label>
                                <span className="text-sm font-mono text-ink-muted">{options.onset_threshold.toFixed(2)}</span>
                              </div>
                              <input
                                type="range"
                                min={0.1}
                                max={0.8}
                                step={0.05}
                                value={options.onset_threshold}
                                onChange={(e) => setOptions((prev) => ({ ...prev, onset_threshold: parseFloat(e.target.value) }))}
                                className="w-full h-2 bg-line/50 rounded-full appearance-none cursor-pointer accent-brass"
                              />
                            </div>
                            <Input
                              label="Min Note Duration (ms)"
                              type="number"
                              min={10}
                              max={500}
                              step={10}
                              value={options.min_note_duration_ms}
                              onChange={(e) => setOptions((prev) => ({ ...prev, min_note_duration_ms: parseInt(e.target.value) }))}
                            />
                            <Checkbox
                              label="Quantize Rhythm"
                              checked={options.quantize_rhythm}
                              onCheckedChange={(checked) => setOptions((prev) => ({ ...prev, quantize_rhythm: checked }))}
                              description="Snap notes to rhythmic grid based on detected tempo"
                            />
                          </div>
                        </Accordion>
                      </div>
                    </SettingsTabs>
                  )}

                  {/* Score Details (Shared) */}
                  <Accordion title="Score Details" defaultOpen={true} icon={<Music className="w-5 h-5" />}>
                    <div className="space-y-4">
                      <div className="grid sm:grid-cols-2 gap-4">
                        <Input
                          label="Title (optional)"
                          value={options.title}
                          onChange={(e) => setOptions((prev) => ({ ...prev, title: e.target.value }))}
                          placeholder="Defaults to filename"
                        />
                        <Input
                          label="Composer (optional)"
                          value={options.composer}
                          onChange={(e) => setOptions((prev) => ({ ...prev, composer: e.target.value }))}
                          placeholder="Composer name"
                        />
                      </div>

                      <div className="grid sm:grid-cols-2 gap-4">
                        <Select
                          label="Key Signature"
                          value={options.override_key}
                          onValueChange={(v) => setOptions((prev) => ({ ...prev, override_key: v }))}
                          options={KEY_OPTIONS}
                        />
                        <Select
                          label="Time Signature"
                          value={options.override_time}
                          onValueChange={(v) => setOptions((prev) => ({ ...prev, override_time: v }))}
                          options={TIME_OPTIONS}
                        />
                      </div>

                      <div className="mt-4">
                        <label className="form-label">Transpose (semitones)</label>
                        <Input
                          type="number"
                          min={-24}
                          max={24}
                          step={1}
                          value={options.transpose_semitones}
                          onChange={(e) => setOptions((prev) => ({ ...prev, transpose_semitones: parseInt(e.target.value) || 0 }))}
                          hint="Use +2 to convert Concert C to written B♭ Trumpet"
                        />
                      </div>

                      <Checkbox
                        label="Label padded cutoff bars with [cutoff]"
                        checked={options.mark_cutoffs}
                        onCheckedChange={(checked) => setOptions((prev) => ({ ...prev, mark_cutoffs: checked }))}
                        description="Mark measures that were completed with rests due to torn/cutoff edges"
                      />
                    </div>
                  </Accordion>
                </CardContent>
              </Card>

              {/* Submit Button */}
              <Button
                onClick={handleSubmit}
                disabled={isSubmitting || !hasInput}
                className="w-full py-4 text-lg"
                size="xl"
              >
                {isSubmitting ? (
                  <>
                    <span className="animate-spin">⟳</span>
                    Starting Restoration...
                  </>
                ) : (
                  <>
                    <Music className="w-5 h-5" />
                    Scan and Restore Score
                  </>
                )}
              </Button>

              <p className="text-center text-sm text-ink-muted mt-3">
                Free tier: 20 restorations/month • Processing typically 30-90 seconds per page
              </p>
            </div>

            {/* Sidebar */}
            <div className="hidden lg:block">
              <div className="sticky top-24 space-y-6">
                {/* Tips */}
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Sparkles className="w-5 h-5" />
                      Tips for Best Results
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ul className="space-y-3 text-sm text-ink-muted">
                      {[
                        'Use good lighting — avoid shadows across the page',
                        'Include all four corners of the page in the frame',
                        'Hold camera parallel to the page (not at an angle)',
                        'For audio: play clearly, minimize background noise',
                        'Set key/time signature if torn off the page',
                      ].map((tip, index) => (
                        <li key={index} className="flex items-start gap-3 animate-slide-up" style={{ animationDelay: `${index * 80}ms` }}>
                          <span className="flex-shrink-0 w-6 h-6 rounded-full bg-sage flex items-center justify-center text-[#24382E] text-xs font-bold">{index + 1}</span>
                          <span>{tip}</span>
                        </li>
                      ))}
                    </ul>
                  </CardContent>
                </Card>

                {/* Supported Formats */}
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      <Music className="w-5 h-5" />
                      Supported Formats
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="space-y-3 text-sm">
                      <div>
                        <p className="font-medium text-ink mb-1">Images & PDFs</p>
                        <p className="text-ink-muted">PNG, JPG, TIFF, BMP, PDF (multi-page)</p>
                      </div>
                      <div>
                        <p className="font-medium text-ink mb-1">Audio</p>
                        <p className="text-ink-muted">MP3, WAV, FLAC, OGG, M4A, WebM</p>
                      </div>
                      <div className="pt-3 border-t border-line">
                        <p className="font-medium text-ink mb-1">Output</p>
                        <p className="text-ink-muted">PDF (vector), MusicXML (editable)</p>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                {/* Limits */}
                <Card className="bg-warning/30 border-warning-border">
                  <CardContent className="pt-0">
                    <div className="flex items-start gap-3">
                      <Shield className="w-5 h-5 text-warning-text flex-shrink-0 mt-0.5" />
                      <div>
                        <p className="font-medium text-warning-text">Accuracy Notice</p>
                        <p className="text-sm text-warning-text mt-1">
                          OMR and audio transcription are experimental. Rhythms, rests, and dynamics
                          may be incorrect. Always review the MusicXML in MuseScore before printing.
                        </p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </div>
            </div>
          </div>
        </div>
      </main>
      <Footer />
    </div>
  )
}