import index from '../assets/samples/index.json'

const files = import.meta.glob<string>('../assets/samples/*.flac', { query: '?url', import: 'default', eager: true })

/**
 * Recorded notes of one instrument, one after another in a single file. scripts/make_samples.py makes them.
 * [pitch, start, loop start, loop end] can be held. [pitch, start, end] dies away by itself, like a piano.
 */
export type Sample = [pitch: number, start: number, ...marks: number[]]

export interface Sound {
  buffer: AudioBuffer
  samples: Sample[]
}

const loaded = new Map<number, Promise<Sound>>()

/** Gets the sound for a General MIDI program, counted from 1. */
export function loadSound(context: AudioContext, program: number): Promise<Sound> {
  let sound = loaded.get(program)
  if (!sound) {
    sound = fetchSound(context, program)
    sound.catch(() => loaded.delete(program)) // so the next try starts again
    loaded.set(program, sound)
  }
  return sound
}

async function fetchSound(context: AudioContext, program: number): Promise<Sound> {
  try {
    const response = await fetch(files[`../assets/samples/${program}.flac`])
    // The iPhone app hands over sound files without an HTTP status, which reads as 0 and not ok.
    if (response.status >= 400) throw new Error(response.statusText)
    const buffer = await context.decodeAudioData(await response.arrayBuffer())
    return { buffer, samples: samplesOf(program) }
  } catch {
    throw new Error('The sound of this instrument could not be loaded. Check your connection and try again.')
  }
}

export const samplesOf = (program: number) => (index as unknown as Record<string, Sample[]>)[program]

export const nearest = (samples: Sample[], midi: number) =>
  samples.reduce((best, sample) => (Math.abs(sample[0] - midi) < Math.abs(best[0] - midi) ? sample : best))

const FADE = { held: 0.04, dying: 0.12 } // how fast a note ends, as a time constant in seconds

/** Plays one note, from `on` to `off` on the context's clock. */
export function playNote({ buffer, samples }: Sound, midi: number, on: number, off: number, level: number, out: AudioNode) {
  const [pitch, start, ...marks] = nearest(samples, midi)
  const source = out.context.createBufferSource()
  const gain = out.context.createGain()
  source.buffer = buffer
  source.playbackRate.value = 2 ** ((midi - pitch) / 12)
  source.connect(gain).connect(out)
  const held = marks.length === 2
  if (held) {
    source.loop = true
    ;[source.loopStart, source.loopEnd] = marks
    source.start(on, start)
  } else {
    source.start(on, start, marks[0] - start)
  }
  const fade = held ? FADE.held : FADE.dying
  gain.gain.setValueAtTime(level, on)
  gain.gain.setTargetAtTime(0, off, fade)
  source.stop(off + 7 * fade)
}
