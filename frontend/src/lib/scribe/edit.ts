import type { ScoreEvent } from './types'

const LENGTHS = [3, 4, 6, 8, 9, 12, 18, 24, 36, 48, 72, 96]
const LOWEST = 54 // F sharp 3, all valves down
const HIGHEST = 88 // E 6

export type Edit =
  | 'up' | 'down' | 'octaveUp' | 'octaveDown'
  | 'longer' | 'shorter' | 'staccato' | 'slur' | 'add' | 'delete'

const STEPS: Partial<Record<Edit, number>> = { up: 1, down: -1, octaveUp: 12, octaveDown: -12 }

/** Changes one note and returns the new list. Later notes keep their place in the bar, except after `add`. */
export function editScore(events: ScoreEvent[], index: number, edit: Edit): ScoreEvent[] {
  const note = events[index]
  if (!note) return events
  const replace = (change: Partial<ScoreEvent>) => events.map((e, i) => (i === index ? { ...e, ...change } : e))

  const step = STEPS[edit]
  if (step) {
    const midi = note.midi + step
    return midi < LOWEST || midi > HIGHEST ? events : replace({ midi })
  }
  switch (edit) {
    case 'staccato':
      return replace({ staccato: !note.staccato })
    case 'slur':
      return replace({ slur: !note.slur })
    case 'delete':
      return events.filter((_, i) => i !== index)
    case 'shorter':
      return replace({ len: LENGTHS.filter((l) => l < note.len).pop() ?? note.len })
    case 'longer': {
      const len = LENGTHS.find((l) => l > note.len) ?? note.len
      const end = note.pos + len
      return replace({ len }).flatMap((e, i) => {
        if (i <= index || e.pos >= end) return [e]
        const left = e.pos + e.len - end
        return left > 0 ? [{ ...e, pos: end, len: left }] : []
      })
    }
    case 'add': {
      const added = { ...note, pos: note.pos + note.len, slur: false, dyn: '' }
      return [
        ...events.slice(0, index + 1),
        added,
        ...events.slice(index + 1).map((e) => ({ ...e, pos: e.pos + added.len })),
      ]
    }
    default:
      return events
  }
}
