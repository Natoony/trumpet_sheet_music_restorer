import { heard, TRANSPOSE } from './score.js'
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

const VOLUME: Record<string, number> = { p: 0.3, mp: 0.55, mf: 1, f: 1.5, ff: 2 }

/** Plays the written notes at sounding pitch. Returns a function that stops them. */
export function playScore(
  events: ScoreEvent[],
  { bpm, swing }: Pick<ScoreSettings, 'bpm' | 'swing'>,
  speed: number,
  onNote: (index: number) => void,
  onEnd: () => void,
) {
  const ctx = audioContext()
  const out = ctx.createGain()
  out.connect(ctx.destination)
  const seconds = (tick: number) => (heard(tick, swing) * 60) / (bpm * speed)
  const from = seconds(events[0]?.pos ?? 0)
  const begin = ctx.currentTime + 0.1
  let level = 1
  let end = 0
  const timers = events.map((event, index) => {
    level = VOLUME[event.dyn] ?? level
    const on = seconds(event.pos) - from
    const full = seconds(event.pos + event.len) - from
    const off = event.staccato ? (on + full) / 2 : full
    end = Math.max(end, full)
    const tone = ctx.createOscillator()
    const softer = ctx.createBiquadFilter()
    const gain = ctx.createGain()
    tone.type = 'sawtooth'
    tone.frequency.value = 440 * 2 ** ((event.midi - TRANSPOSE - 69) / 12)
    softer.frequency.value = 2200
    const attack = Math.min(0.025, (off - on) / 4)
    gain.gain.setValueAtTime(0, begin + on)
    gain.gain.linearRampToValueAtTime(0.13 * level, begin + on + attack)
    gain.gain.setValueAtTime(0.13 * level, begin + Math.max(off - 0.03, on + attack))
    gain.gain.linearRampToValueAtTime(0, begin + off)
    tone.connect(softer).connect(gain).connect(out)
    tone.start(begin + on)
    tone.stop(begin + off + 0.02)
    return setTimeout(() => onNote(index), (on + 0.1) * 1000)
  })
  timers.push(setTimeout(onEnd, (end + 0.3) * 1000))
  return () => {
    timers.forEach(clearTimeout)
    out.disconnect()
  }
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
