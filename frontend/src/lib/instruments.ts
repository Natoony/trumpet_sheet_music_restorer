import list from '../../../instruments.json'
import { layoutBars, spell } from './scribe/score.js'
import type { ScoreEvent } from './scribe/types'

export type Clef = 'treble' | 'bass' | 'alto' | 'tenor'

/** See docs/instruments.md. `diatonic`, `chromatic` and `octave` go from the note it reads to the note that is heard. */
export interface Instrument {
  id: string
  name: string
  family: string
  also?: string
  diatonic: number
  chromatic: number
  octave: number
  clefs: Clef[]
  range: [low: number, high: number]
  program: number
  valves?: boolean
}

export const INSTRUMENTS = list as unknown as Instrument[]
export const CONCERT = INSTRUMENTS[0]
export const instrumentOf = (id: string | null) => INSTRUMENTS.find((i) => i.id === id)

/** Semitones from the note it reads to the note that is heard. */
export const sounds = (instrument: Instrument) => instrument.chromatic + 12 * instrument.octave

/** The key after moving by some semitones, with as few sharps or flats as possible. Same rule as the server. */
export function moveKey(fifths: number, semitones: number): number {
  const shift = (((7 * semitones) % 12) + 12) % 12
  if (!shift) return fifths
  return [shift - 12, shift]
    .sort((a, b) => Math.abs(a) - Math.abs(b))
    .map((move) => fifths + move)
    .reduce((best, key) => (Math.abs(key) < Math.abs(best) ? key : best))
}

// The note on the middle line of each clef, counted in steps from the lowest C.
const MIDDLE: Record<Clef, number> = { treble: 34, bass: 22, alto: 28, tenor: 26 }
const FAR = 6 // on average, more steps than this from the middle line needs another clef

export function chooseClef(clefs: Clef[], places: number[]): Clef {
  const average = places.reduce((sum, place) => sum + place, 0) / places.length
  return clefs.find((clef) => Math.abs(average - MIDDLE[clef]) <= FAR) ?? clefs[0]
}

const SIGNS: Record<number, string> = { [-1]: '♭', 0: '', 1: '♯' }

export function noteName(midi: number, fifths: number): string {
  const { step, alter, octave } = spell(midi, fifths)
  return `${'CDEFGAB'[step]}${SIGNS[alter]}${octave}`
}

/** Writes notes that are at concert pitch the way an instrument reads them. */
export function arrange(events: ScoreEvent[], fifths: number, instrument: Instrument) {
  const up = -sounds(instrument)
  const key = moveKey(fifths, up)
  const written = events.map((event) => ({ ...event, midi: event.midi + up }))
  const places = written.map(({ midi }) => {
    const { step, octave } = spell(midi, key)
    return step + 7 * octave
  })
  return { events: written, fifths: key, clef: chooseClef(instrument.clefs, places) }
}

export interface NoteOutOfRange {
  bar: string
  note: string
}

export function outOfRange(written: ScoreEvent[], fifths: number, instrument: Instrument, beats: number, beatType: number): NoteOutOfRange[] {
  const [low, high] = instrument.range
  const { barLen } = layoutBars([], beats, beatType)
  return written
    .filter(({ midi }) => midi < low || midi > high)
    .map(({ midi, pos }) => ({ bar: String(Math.floor(pos / barLen) + 1), note: noteName(midi, fifths) }))
}
