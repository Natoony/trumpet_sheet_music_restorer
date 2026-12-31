import { loadSound, playNote, type Sound } from '../sounds'
import { heard } from './score.js'
import type { HeardNote, ScoreEvent, ScoreSettings } from './types'

const SAMPLE_RATE = 22050 // what engine.js expects
const MAX_MINUTES = 10

let context: AudioContext | null = null

/** One context for the whole app. Browsers only let it start from a tap or a click. */
function audioContext() {
  context ??= new AudioContext()
  if (context.state !== 'running') void context.resume()
  return context
}

export interface Recording {
  buffer: AudioBuffer
  samples: Float32Array
}

export async function decode(blob: Blob): Promise<Recording> {
  let buffer: AudioBuffer
  try {
    buffer = await audioContext().decodeAudioData(await blob.arrayBuffer())
  } catch {
    throw new Error('This browser cannot read that file. Try an MP3, WAV or M4A recording.')
  }
  if (buffer.duration > MAX_MINUTES * 60) throw new Error(`Recordings can be up to ${MAX_MINUTES} minutes long.`)
  const offline = new OfflineAudioContext(1, Math.ceil(buffer.duration * SAMPLE_RATE), SAMPLE_RATE)
  const source = offline.createBufferSource()
  source.buffer = buffer
  source.connect(offline.destination)
  source.start()
  return { buffer, samples: (await offline.startRendering()).getChannelData(0) }
}

/** Finds the notes in a recording, in a worker so the page stays usable. */
export function listen(samples: Float32Array, onProgress: (done: number) => void): Promise<HeardNote[]> {
  const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' })
  return new Promise<HeardNote[]>((resolve, reject) => {
    worker.onmessage = ({ data }) => {
      if (data.error) reject(new Error(data.error))
      else if (data.result) resolve(data.result.notes)
      else onProgress(data.progress)
    }
    worker.onerror = () => reject(new Error('The listening engine stopped. Reload the page and try again.'))
    worker.postMessage(samples)
  }).finally(() => worker.terminate())
}

export interface Recorder {
  stop: () => Promise<Blob>
  cancel: () => void
}

export async function record(): Promise<Recorder> {
  let stream: MediaStream
  setAudioSession('auto')
  try {
    // Voice clean-up treats a held note as background noise and removes it.
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    })
  } catch {
    throw new Error('The microphone is not available. Allow it in your settings, or choose a recording instead.')
  }
  const recorder = new MediaRecorder(stream)
  const chunks: Blob[] = []
  recorder.ondataavailable = (event) => chunks.push(event.data)
  const release = () => stream.getTracks().forEach((track) => track.stop())
  recorder.start(1000)
  return {
    stop: () =>
      new Promise((resolve) => {
        recorder.onstop = () => {
          release()
          resolve(new Blob(chunks, { type: recorder.mimeType }))
        }
        recorder.stop()
      }),
    cancel: () => {
      if (recorder.state !== 'inactive') recorder.stop()
      release()
    },
  }
}

const VOLUME: Record<string, number> = { ppp: 0.15, pp: 0.2, p: 0.3, mp: 0.55, mf: 1, f: 1.5, ff: 2, fff: 2.3 }

/**
 * Plays notes that are at concert pitch with the sound of a General MIDI program. Call it from a tap or a click.
 * Returns a function that stops them. `onEnd` gets the problem if the sound could not be loaded.
 */
export function playScore(
  events: ScoreEvent[],
  { bpm, swing }: Pick<ScoreSettings, 'bpm' | 'swing'>,
  speed: number,
  program: number,
  onNote: (index: number) => void,
  onEnd: (problem?: unknown) => void,
) {
  setAudioSession('playback')
  const ctx = audioContext()
  const out = ctx.createDynamicsCompressor() // only holds back peaks, so loud notes do not crackle
  out.threshold.value = -6
  out.ratio.value = 20
  out.connect(ctx.destination)
  let timers: ReturnType<typeof setTimeout>[] = []
  let stopped = false

  const start = (sound: Sound) => {
    if (stopped) return
    const seconds = (tick: number) => (heard(tick, swing) * 60) / (bpm * speed)
    const from = seconds(events[0]?.pos ?? 0)
    const begin = ctx.currentTime + 0.1
    let level = 1
    let end = 0
    timers = events.map((event, index) => {
      level = VOLUME[event.dyn] ?? level
      const on = seconds(event.pos) - from
      const full = seconds(event.pos + event.len) - from
      const off = event.staccato ? (on + full) / 2 : full
      end = Math.max(end, full)
      playNote(sound, event.midi, begin + on, begin + off, 0.8 * level, out)
      return setTimeout(() => onNote(index), (on + 0.1) * 1000)
    })
    timers.push(setTimeout(onEnd, (end + 0.3) * 1000))
  }
  loadSound(ctx, program).then(start).catch((problem) => stopped || onEnd(problem))

  return () => {
    stopped = true
    timers.forEach(clearTimeout)
    out.disconnect()
  }
}

/** On an iPhone, 'playback' is heard even when the ring switch is on silent, but it blocks the microphone. */
function setAudioSession(type: 'auto' | 'playback') {
  const { audioSession } = navigator as Navigator & { audioSession?: { type: string } }
  if (audioSession) audioSession.type = type
}

export function playRecording(buffer: AudioBuffer, onEnd: () => void) {
  const ctx = audioContext()
  const source = ctx.createBufferSource()
  source.buffer = buffer
  source.connect(ctx.destination)
  source.onended = onEnd
  source.start()
  return () => {
    source.onended = null
    source.stop()
  }
}
