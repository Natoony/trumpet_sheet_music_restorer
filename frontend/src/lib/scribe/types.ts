import type { Clef } from '../instruments'

/** A note the listening engine heard. Times are in seconds and `midi` is the sounding pitch. */
export interface HeardNote {
  midi: number
  start: number
  end: number
  db: number
  legato: boolean
}

/** A note in a score. `midi` is concert pitch until instruments.ts arranges it for a player, and `pos` and `len` count 24 ticks to a quarter note. */
export interface ScoreEvent {
  midi: number
  pos: number
  len: number
  staccato: boolean
  slur: boolean
  dyn: string
}

export interface ScoreSettings {
  title: string
  bpm: number
  fifths: number
  beats: number
  beatType: number
  swing: boolean
  expression: boolean
  clef: Clef
}
