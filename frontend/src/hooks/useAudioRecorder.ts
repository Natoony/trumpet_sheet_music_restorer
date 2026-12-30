import { useRef, useState, useCallback, useEffect } from 'react'

export interface AudioRecorderState {
  isRecording: boolean
  isPaused: boolean
  duration: number
  audioBlob: Blob | null
  audioUrl: string | null
  error: string | null
  volume: number // 0-1 for visualization
}

export interface AudioRecorderControls {
  startRecording: () => Promise<void>
  stopRecording: () => void
  pauseRecording: () => void
  resumeRecording: () => void
  clearRecording: () => void
}

export function useAudioRecorder(
  options: {
    mimeType?: string
    audioBitsPerSecond?: number
    onDataAvailable?: (blob: Blob) => void
  } = {}
): [AudioRecorderState, AudioRecorderControls] {
  const {
    mimeType = 'audio/webm;codecs=opus',
    audioBitsPerSecond = 128000,
    onDataAvailable,
  } = options

  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const audioChunksRef = useRef<Blob[]>([])
  const streamRef = useRef<MediaStream | null>(null)
  const animationFrameRef = useRef<number | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const startTimeRef = useRef<number>(0)
  const pauseTimeRef = useRef<number>(0)
  const totalPausedDurationRef = useRef<number>(0)

  const [state, setState] = useState<AudioRecorderState>({
    isRecording: false,
    isPaused: false,
    duration: 0,
    audioBlob: null,
    audioUrl: null,
    error: null,
    volume: 0,
  })

  const updateVolume = useCallback(() => {
    if (!analyserRef.current || !state.isRecording || state.isPaused) {
      if (state.volume > 0) {
        setState((prev) => ({ ...prev, volume: 0 }))
      }
      animationFrameRef.current = requestAnimationFrame(updateVolume)
      return
    }

    const dataArray = new Uint8Array(analyserRef.current.frequencyBinCount)
    analyserRef.current.getByteFrequencyData(dataArray)
    const average = dataArray.reduce((a, b) => a + b, 0) / dataArray.length
    const normalizedVolume = Math.min(average / 128, 1)

    setState((prev) => ({ ...prev, volume: normalizedVolume }))
    animationFrameRef.current = requestAnimationFrame(updateVolume)
  }, [state.isRecording, state.isPaused])

  const startRecording = useCallback(async () => {
    try {
      setState((prev) => ({ ...prev, error: null }))

      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream

      const audioContext = new AudioContext()
      audioContextRef.current = audioContext

      const analyser = audioContext.createAnalyser()
      analyser.fftSize = 256
      analyserRef.current = analyser

      const source = audioContext.createMediaStreamSource(stream)
      source.connect(analyser)

      const mediaRecorder = new MediaRecorder(stream, {
        mimeType,
        audioBitsPerSecond,
      })
      mediaRecorderRef.current = mediaRecorder

      audioChunksRef.current = []
      startTimeRef.current = Date.now()
      totalPausedDurationRef.current = 0

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data)
          onDataAvailable?.(event.data)
        }
      }

      mediaRecorder.onstop = () => {
        const blob = new Blob(audioChunksRef.current, { type: mimeType })
        const url = URL.createObjectURL(blob)
        setState((prev) => ({
          ...prev,
          audioBlob: blob,
          audioUrl: url,
          isRecording: false,
        }))
      }

      mediaRecorder.start(100) // Collect data every 100ms
      setState((prev) => ({ ...prev, isRecording: true, isPaused: false }))

      // Start volume visualization
      animationFrameRef.current = requestAnimationFrame(updateVolume)
    } catch (err) {
      const error = err instanceof Error ? err.message : 'Failed to start recording'
      setState((prev) => ({ ...prev, error }))
      console.error('Audio recording error:', err)
    }
  }, [mimeType, audioBitsPerSecond, onDataAvailable, updateVolume])

  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current && state.isRecording) {
      mediaRecorderRef.current.stop()
    }

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }

    if (audioContextRef.current) {
      audioContextRef.current.close()
      audioContextRef.current = null
    }

    if (animationFrameRef.current) {
      cancelAnimationFrame(animationFrameRef.current)
      animationFrameRef.current = null
    }

    setState((prev) => ({ ...prev, isRecording: false, isPaused: false, volume: 0 }))
  }, [state.isRecording])

  const pauseRecording = useCallback(() => {
    if (mediaRecorderRef.current && state.isRecording && !state.isPaused) {
      mediaRecorderRef.current.pause()
      pauseTimeRef.current = Date.now()
      setState((prev) => ({ ...prev, isPaused: true }))
    }
  }, [state.isRecording, state.isPaused])

  const resumeRecording = useCallback(() => {
    if (mediaRecorderRef.current && state.isRecording && state.isPaused) {
      mediaRecorderRef.current.resume()
      totalPausedDurationRef.current += Date.now() - pauseTimeRef.current
      setState((prev) => ({ ...prev, isPaused: false }))
    }
  }, [state.isRecording, state.isPaused])

  const clearRecording = useCallback(() => {
    if (state.audioUrl) {
      URL.revokeObjectURL(state.audioUrl)
    }
    audioChunksRef.current = []
    setState((prev) => ({
      ...prev,
      audioBlob: null,
      audioUrl: null,
      duration: 0,
      volume: 0,
    }))
  }, [state.audioUrl])

  // Update duration
  useEffect(() => {
    let interval: ReturnType<typeof setInterval>

    if (state.isRecording && !state.isPaused) {
      interval = setInterval(() => {
        const elapsed = Date.now() - startTimeRef.current - totalPausedDurationRef.current
        setState((prev) => ({ ...prev, duration: elapsed }))
      }, 100)
    }

    return () => {
      if (interval) clearInterval(interval)
    }
  }, [state.isRecording, state.isPaused])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (animationFrameRef.current) {
        cancelAnimationFrame(animationFrameRef.current)
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop())
      }
      if (audioContextRef.current) {
        audioContextRef.current.close()
      }
      if (state.audioUrl) {
        URL.revokeObjectURL(state.audioUrl)
      }
    }
  }, [state.audioUrl])

  return [
    state,
    {
      startRecording,
      stopRecording,
      pauseRecording,
      resumeRecording,
      clearRecording,
    },
  ]
}