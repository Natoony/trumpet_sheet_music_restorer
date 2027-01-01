import type { ScoreEvent } from './scribe/types'

const TICKS = 24 // to a quarter note, as in ScoreEvent
const GRACE = 3
const SEMITONES: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 }
const QUARTERS: Record<string, number> = { whole: 4, half: 2, quarter: 1, eighth: 0.5, '16th': 0.25 }

export interface Tune {
  /** In the order they are heard, so repeated bars are there twice. Time runs at `bpm`, so slower passages take more ticks. */
  events: ScoreEvent[]
  /** The bar number each event is in. */
  bars: string[]
  /** Quarter notes a minute at the start, if the page said so. */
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
 * shortcut: gradual changes (rit., accel.) and tempos without a number are not followed, until the reader gives their length and speed.
 */
export function readMusicXml(xml: string): Tune {
  const measures = [...new DOMParser().parseFromString(xml, 'text/xml').querySelectorAll('part > measure')]
  let divisions = 1
  let dyn = ''
  const bpm = measures.map(tempoOf).find(Boolean) ?? null
  let pace = 1 // how much longer notes last than at the first tempo
  const read = measures.map((measure) => {
    const notes: Note[] = []
    let at = 0
    let graces: Note[] = []
    for (const element of measure.children) {
      divisions = numberIn(element, 'divisions') || divisions
      dyn = element.querySelector('dynamics')?.firstElementChild?.tagName ?? dyn
      if (bpm && element.tagName !== 'note') {
        const said = tempoOf(element)
        if (said) pace = bpm / said
        else if (wordsIn(element).some((text) => /\btempo (i|1|primo)\b/i.test(text))) pace = 1
      }
      if (element.tagName !== 'note') continue
      const len = (numberIn(element, ':scope > duration') / divisions) * TICKS * pace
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
  return { events, bars, bpm }
}

const wordsIn = (element: Element) => [...element.querySelectorAll('words')].map((words) => words.textContent ?? '')

function tempoOf(element: Element): number | null {
  const said = Number(element.querySelector('sound[tempo]')?.getAttribute('tempo'))
  const mark = element.querySelector('metronome')
  const beat = mark ? (QUARTERS[mark.querySelector('beat-unit')?.textContent ?? ''] ?? 0) * (mark.querySelector('beat-unit-dot') ? 1.5 : 1) : 0
  const bpm = Math.round(said || beat * parseFloat(mark?.querySelector('per-minute')?.textContent ?? ''))
  return bpm >= 30 && bpm <= 300 ? bpm : null // anything else was misread
}

interface Jump {
  /** The bar it is taken after, and the bar it goes to. */
  at: number
  to: number
  /** The bar the music ends after, the second time. */
  fine?: number
  /** The bar that is left for the coda the second time, and the bar the coda starts at. */
  coda?: [number, number]
}

/**
 * The first D.C. or D.S. that can be followed. One whose segno, Fine or coda was not read is passed over, and so is
 * one that would leave bars with notes unplayed, so no music is lost.
 */
function findJump(measures: Element[]): Jump | undefined {
  const closed = (i: number) => /light-light|light-heavy/.test(measures[i].querySelector('bar-style')?.textContent ?? '') || !!measures[i].querySelector('repeat[direction="backward"]')
  // Words at the end of a bar reach over the next one, and the reader can give them to its first note.
  const endOf = (i: number, sign: Element) => {
    const notes = measures[i].querySelectorAll('note')
    const first = notes[0] && sign.compareDocumentPosition(notes[0]) & Node.DOCUMENT_POSITION_FOLLOWING
    return first && i > 0 && i < measures.length - 1 && !closed(i) && (closed(i - 1) || notes.length > 1) ? i - 1 : i
  }
  const signs = (path: string, text = /(?:)/) =>
    measures.flatMap((measure, i) =>
      [...measure.querySelectorAll(path)]
        .filter((sign) => text.test(sign.textContent ?? ''))
        .map((sign) => ({ start: i, end: endOf(i, sign), text: sign.textContent ?? '' })),
    )
  const segno = signs('segno')[0]
  const fines = signs('words', /^\W*fine\b/i)
  const codas = signs('coda')
  const target = [...codas, ...signs('words', /^\W*coda\b/i)].reduce((last, { start }) => Math.max(last, start), -1)
  const leave = [...signs('words', /^\W*to\s*coda\b/i), ...codas].find(({ start }) => start < target)

  const hasNotes = (first: number, end?: number) => measures.slice(first, end).some((measure) => measure.querySelector('note > pitch'))

  for (const { end: at, text } of signs('words', /^\W*(d\W*[cs]\b|da capo|dal segno)/i)) {
    const to = /^\W*(d\W*c\b|da)/i.test(text) ? 0 : segno?.start
    if (to === undefined || to > at) continue
    const within = (bar: number) => bar >= to && bar <= at
    const coda: Jump['coda'] = leave && within(leave.end) && target > at && !hasNotes(at + 1, target) ? [leave.end, target] : undefined
    const fine = hasNotes(at + 1) ? undefined : fines.find(({ end }) => within(end))?.end
    if (/coda/i.test(text)) {
      if (coda) return { at, to, coda }
    } else if (fine !== undefined || !/fine/i.test(text)) return { at, to, fine, coda: fine === undefined ? coda : undefined }
  }
}

/** The bars in the order they are played, following repeat signs, numbered endings, and one D.C. or D.S. */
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

  const isLastEnding = (i: number) => {
    const next = endings.findIndex((other, j) => j > i && other !== endings[i])
    return !endings[i]!.includes(1) && (next < 0 || !endings[next])
  }

  let jump = findJump(measures)
  let back: Jump | undefined // set from the jump back until the coda: repeats are then not played again
  const order: number[] = []
  let from = 0
  let pass = 1
  for (let i = 0; i < signs.length; i++) {
    const { forward, backward } = signs[i]
    const ending = endings[i]
    if (back) {
      if (ending && !isLastEnding(i)) continue
      order.push(i)
      if (i === back.fine) break
      if (i === back.coda?.[0]) {
        i = back.coda[1] - 1
        from = i + 1
        back = undefined
      }
      continue
    }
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
    } else if (i === jump?.at) {
      back = jump
      jump = undefined
      i = back.to - 1
      pass = 1
    } else if (backward || (ending && endings[i + 1] !== ending)) {
      from = i + 1
      pass = 1
    }
  }
  return order
}
