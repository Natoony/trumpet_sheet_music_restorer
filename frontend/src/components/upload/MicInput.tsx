import { useState, useCallback, useEffect } from 'react'
import { Mic, MicOff, Square, Check, VolumeX, Download } from 'lucide-react'
import { cn } from '../../lib/utils'
import { Button } from '../ui'
import { useAudioRecorder } from '../../hooks'

interface MicInputProps {
  onAudioCapture: (file: File) => void
  disabled?: boolean
  className?: string
  maxDurationSeconds?: number
}

export function MicInput({
  onAudioCapture,
  disabled = false,
  className,
  maxDurationSeconds = 300,
}: MicInputProps) {
  const [recorderState, controls] = useAudioRecorder({
    mimeType: 'audio/webm;codecs=opus',
    audioBitsPerSecond: 128000,
  })
  const [audioUrl, setAudioUrl] = useState<string | null>(null)

  const {
    isRecording,
    isPaused,
    duration,
    audioBlob,
    volume,
    error,
  } = recorderState

  const {
    startRecording,
    stopRecording,
    pauseRecording,
    resumeRecording,
    clearRecording,
  } = controls

  const formatTime = (ms: number) => {
    const totalSeconds = Math.floor(ms / 1000)
    const minutes = Math.floor(totalSeconds / 60)
    const seconds = totalSeconds % 60
    return `${minutes}:${seconds.toString().padStart(2, '0')}`
  }

  const handleStart = useCallback(async () => {
    await startRecording()
  }, [startRecording])

  const handleStop = useCallback(() => {
    stopRecording()
    if (audioBlob) {
      const url = URL.createObjectURL(audioBlob)
      setAudioUrl(url)
      const file = new File([audioBlob], `recording_${Date.now()}.webm`, { type: 'audio/webm' })
      onAudioCapture(file)
    }
  }, [stopRecording, audioBlob, onAudioCapture])

  const handleClear = useCallback(() => {
    clearRecording()
    if (audioUrl) {
      URL.revokeObjectURL(audioUrl)
      setAudioUrl(null)
    }
  }, [clearRecording, audioUrl])

  // Auto-stop at max duration
  useEffect(() => {
    if (isRecording && !isPaused && duration >= maxDurationSeconds * 1000) {
      handleStop()
    }
  }, [isRecording, isPaused, duration, maxDurationSeconds, handleStop])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl)
      }
    }
  }, [audioUrl])

  const progress = Math.min(duration / (maxDurationSeconds * 1000), 1)

  return (
    <div className={cn('space-y-4', className)}>
      {error && (
        <div className="p-4 bg-error border border-error-border rounded-xl text-error-text text-sm flex items-center gap-2">
          <VolumeX className="w-4 h-4 flex-shrink-0" />
          {error}
        </div>
      )}

      {/* Volume visualization */}
      <div className="h-8 relative overflow-hidden rounded-full bg-line/30">
        <div className="absolute inset-0 flex items-center gap-0.5 px-1">
          {Array.from({ length: 40 }).map((_, i) => (
            <div
              key={i}
              className="flex-1 h-1.5 rounded transition-all duration-75 bg-line/30"
              style={{
                height: `${Math.max(3, volume * 30 * (0.3 + Math.random() * 0.7))}px`,
                opacity: volume > 0.1 ? 1 : 0.3,
                backgroundColor: volume > 0.5 ? 'var(--color-brass)' : 'var(--color-ink-muted)',
              }}
            />
          ))}
        </div>
      </div>

      {/* Timer and progress */}
      <div className="flex items-center gap-4">
        <div className="flex-1">
          <div className="flex justify-between text-sm mb-1">
            <span className="font-mono text-ink">{formatTime(duration)}</span>
            <span className="text-ink-muted">{formatTime(maxDurationSeconds * 1000)}</span>
          </div>
          <div className="h-2 bg-line/30 rounded-full overflow-hidden">
            <div
              className="h-full bg-brass rounded-full transition-all duration-100"
              style={{ width: `${progress * 100}%` }}
            />
          </div>
        </div>
      </div>

      {/* Controls */}
      <div className="flex items-center justify-center gap-4">
        {isRecording ? (
          <>
            {isPaused ? (
              <Button variant="primary" size="xl" onClick={resumeRecording} disabled={disabled} className="w-16 h-16 rounded-full">
                <Mic className="w-7 h-7" />
              </Button>
            ) : (
              <Button variant="danger" size="xl" onClick={pauseRecording} disabled={disabled} className="w-16 h-16 rounded-full">
                <Square className="w-7 h-7" />
              </Button>
            )}
            <Button variant="secondary" size="xl" onClick={handleStop} disabled={disabled} className="w-16 h-16 rounded-full">
              <Check className="w-7 h-7" />
            </Button>
          </>
        ) : audioUrl ? (
          <>
            <Button variant="ghost" size="lg" onClick={() => {
              if (audioUrl) {
                const a = document.createElement('a')
                a.href = audioUrl
                a.download = `recording_${Date.now()}.webm`
                a.click()
              }
            }} aria-label="Download recording">
              <Download className="w-6 h-6" />
            </Button>
            <Button variant="secondary" size="lg" onClick={handleClear} aria-label="Clear recording">
              <MicOff className="w-6 h-6" />
            </Button>
            <Button variant="primary" size="lg" onClick={handleStart} disabled={disabled}>
              <Mic className="w-5 h-5" />
              <span className="hidden sm:inline">Record Again</span>
            </Button>
          </>
        ) : (
          <Button variant="primary" size="xl" onClick={handleStart} disabled={disabled} className="w-24 h-24 rounded-full shadow-brass">
            <Mic className="w-10 h-10" />
          </Button>
        )}
      </div>

      {/* Tips */}
      <div className="text-center text-sm text-ink-muted animate-fade-in">
        {isRecording
          ? isPaused
            ? 'Paused — tap mic to resume'
            : 'Recording — tap square to pause, check to finish'
          : audioUrl
          ? 'Recording captured! Tap mic to record again, or download/clear.'
          : 'Tap the microphone to start recording. Hold your instrument close for best results.'}
      </div>
    </div>
  )
}