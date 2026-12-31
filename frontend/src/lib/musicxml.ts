import type { ScoreEvent } from './scribe/types'

const TICKS = 24 // to a quarter note, as in ScoreEvent
const GRACE = 3
const SEMITONES: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 }
const QUARTERS: Record<string, number> = { whole: 4, half: 2, quarter: 1, eighth: 0.5, '16th': 0.25 }

export interface Tune {
  /** In the order they are heard, so repeated bars are there twice. */
  events: ScoreEvent[]
  /** The bar number each event is in. */
  bars: string[]
  /** Quarter notes a minute, if the page said so. */
  bpm: number | null
}

interface Note {
  midi: number
  at: number
  len: number
  tied: boolean
  staccato: boolean
  dyn: string
}

const numberIn = (parent: Element, path: string) => Number(parent.querySelector(path)?.textContent ?? 0)

/**
 * Reads a finished scan for playing. The server saves one line of music at concert pitch,
 * so there are no chords or second voices.
 * shortcut: D.C., D.S. and codas are not followed, and only the first tempo counts, until the reader finds them reliably.
 */
export function readMusicXml(xml: string): Tune {
  const measures = [...new DOMParser().parseFromString(xml, 'text/xml').querySelectorAll('part > measure')]
  let divisions = 1
  let dyn = ''
  const read = measures.map((measure) => {
    const notes: Note[] = []
    let at = 0
    let graces: Note[] = []
    for (const element of measure.children) {
      divisions = numberIn(element, 'divisions') || divisions
      dyn = element.querySelector('dynamics')?.firstElementChild?.tagName ?? dyn
      if (element.tagName !== 'note') continue
      const len = (numberIn(element, ':scope > duration') / divisions) * TICKS
      if (element.querySelector(':scope > pitch')) {
        const note = {
          midi: 12 * (numberIn(element, 'octave') + 1) + SEMITONES[element.querySelector('step')!.textContent!] + numberIn(element, 'alter'),
          at,
          len,
          tied: !!element.querySelector(':scope > tie[type="stop"]'),
          staccato: !!element.querySelector('staccato, staccatissimo'),
          dyn,
        }
        if (element.querySelector(':scope > grace')) {
          graces.push(note)
          continue
        }
        // Grace notes take their time from the note they lead to.
        const each = Math.min(GRACE, len / 2 / Math.max(graces.length, 1))
        graces.forEach((grace, i) => notes.push({ ...grace, at: at + i * each, len: each }))
        note.at += graces.length * each
        note.len -= graces.length * each
        notes.push(note)
      }
      graces = []
      at += len
    }
    return { notes, length: at, bar: measure.getAttribute('number') ?? '' }
  })

  const events: ScoreEvent[] = []
  const bars: string[] = []
  let start = 0
  for (const index of playOrder(measures)) {
    const { notes, length, bar } = read[index]
    for (const { at, tied, ...note } of notes) {
      const pos = start + at
      const last = events[events.length - 1]
      if (tied && last?.midi === note.midi && Math.abs(last.pos + last.len - pos) < 0.01) {
        last.len += note.len
      } else {
        events.push({ ...note, pos, slur: false })
        bars.push(bar)
      }
    }
    start += length
  }
  return { events, bars, bpm: tempoOf(measures) }
}

function tempoOf(measures: Element[]): number | null {
  for (const measure of measures) {
    const said = Number(measure.querySelector('sound[tempo]')?.getAttribute('tempo'))
    const mark = measure.querySelector('metronome')
    const beat = mark ? (QUARTERS[mark.querySelector('beat-unit')?.textContent ?? ''] ?? 0) * (mark.querySelector('beat-unit-dot') ? 1.5 : 1) : 0
    const bpm = Math.round(said || beat * parseFloat(mark?.querySelector('per-minute')?.textContent ?? ''))
    if (bpm >= 30 && bpm <= 300) return bpm // anything else was misread
  }
  return null
}

/** The bars in the order they are played, following repeat signs and numbered endings. */
function playOrder(measures: Element[]): number[] {
  const signs = measures.map((measure) => ({
    forward: !!measure.querySelector('repeat[direction="forward"]'),
    backward: measure.querySelector('repeat[direction="backward"]'),
    opens: measure.querySelector('ending[type="start"]')?.getAttribute('number')?.match(/\d+/g)?.map(Number),
    closes: !!measure.querySelector('ending[type="stop"], ending[type="discontinue"]'),
  }))
  // Which times through each bar belongs to, for bars under a numbered ending.
  const endings: (number[] | undefined)[] = []
  signs.forEach(({ opens }, first) => {
    if (!opens) return
    let last = first
    while (last < signs.length && !signs[last].closes && !signs[last].backward && !signs[last + 1]?.opens) last++
    if (last >= signs.length) last = first // the end was not read
    for (let i = first; i <= last; i++) endings[i] = opens
  })

  const order: number[] = []
  let from = 0
  let pass = 1
  for (let i = 0; i < signs.length; i++) {
    const { forward, backward } = signs[i]
    const ending = endings[i]
    if (forward && i !== from) {
      from = i
      pass = 1
    }
    // The first time through nothing is skipped, so a misread ending never loses music.
    const skipped = pass > 1 && ending && !ending.includes(pass)
    if (!skipped) order.push(i)
    else if (endings[i + 1]) continue
    const more = ending && (ending.includes(1) || signs[i + 1]?.opens) ? 1 : 0
    const times = ending ? Math.max(...ending) + more : Number(backward?.getAttribute('times')) || 2
    if (backward && pass < times && !skipped) {
      pass++
      i = from - 1
    } else if (backward || (ending && endings[i + 1] !== ending)) {
      from = i + 1
      pass = 1
    }
  }
  return order
}
