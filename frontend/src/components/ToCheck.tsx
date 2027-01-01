import type { Instrument, NoteOutOfRange } from '../lib/instruments'
import { Notice } from './Notice'

const SHOWN = 8

const listed = (items: string[]) =>
  items.slice(0, SHOWN).join(', ') + (items.length > SHOWN ? ` and ${items.length - SHOWN} more` : '')

export function OutOfRange({ notes, instrument }: { notes: NoteOutOfRange[]; instrument: Instrument }) {
  if (!notes.length) return null
  return (
    <Notice tone="caution">
      {notes.length === 1 ? '1 note is' : `${notes.length} notes are`} outside the usual written range for{' '}
      {instrument.name}: {listed(notes.map(({ note, bar }) => `${note} in ${barName(bar)}`))}. They were kept as they are.
    </Notice>
  )
}

export interface BarsToCheck {
  text: string
  bars: number[]
}

/** What the reader was unsure about or left out. */
export function ToCheck({ items }: { items: BarsToCheck[] }) {
  if (!items.length) return null
  return (
    <details open className="border-y border-line py-1">
      <summary className="flex min-h-[44px] cursor-pointer items-center font-semibold">Compare with the page</summary>
      <ul className="grid gap-x-8 gap-y-3 pb-4 pt-1 sm:grid-cols-2">
        {items.map(({ text, bars }) => (
          <li key={text} className="max-w-prose leading-snug">
            {text}
            {bars.length > 0 && (
              <span className="block text-[0.9375rem] text-ink-soft">
                {barList(bars)}
              </span>
            )}
          </li>
        ))}
      </ul>
    </details>
  )
}

const barName = (bar: string) => (bar === '0' ? 'the pickup' : `bar ${bar}`)

/** Every bar by number, because a list to work through is no use cut short. */
export function barList(saved: (number | string)[]) {
  const bars = saved.map(Number) // some are saved as text
  const numbered = bars.filter(Boolean)
  const numbers = numbered.length ? `${numbered.length === 1 ? 'bar' : 'bars'} ${numbered.join(', ')}` : ''
  const text = [bars.includes(0) && 'the pickup', numbers].filter(Boolean).join(' and ')
  return text[0].toUpperCase() + text.slice(1)
}
