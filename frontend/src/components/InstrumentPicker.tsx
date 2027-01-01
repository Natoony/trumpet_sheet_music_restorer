import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { INSTRUMENTS, instrumentOf, type Instrument } from '../lib/instruments'

const plain = (text: string) => text.toLowerCase().replace(/♭/g, 'b').replace(/♯/g, '#')
const TEXT = new Map(INSTRUMENTS.map((i) => [i.id, plain(`${i.name} ${i.family} ${i.also ?? ''}`)]))

/** Every word has to appear somewhere, so "sax alto" and "Bb trumpet" both work. */
export function findInstruments(search: string): Instrument[] {
  const words = plain(search).split(/\s+/).filter(Boolean)
  return INSTRUMENTS.filter((i) => words.every((word) => TEXT.get(i.id)!.includes(word)))
}

interface Props {
  label: string
  hint?: ReactNode
  /** An instrument id, or an empty string while nothing is chosen. */
  value: string
  onChange: (id: string) => void
  required?: boolean
}

const onPhone = () => !window.matchMedia('(min-width: 640px)').matches

/** A field that searches the instruments as you type, grouped by family. */
export function InstrumentPicker({ label, hint, value, onChange, required }: Props) {
  const id = useId()
  const [search, setSearch] = useState<string | null>(null) // null while the list is closed
  const [active, setActive] = useState(0)
  const box = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const open = search !== null
  const found = useMemo(() => findInstruments(search ?? ''), [search])
  const families = [...new Set(found.map((i) => i.family))]
  const optionId = (instrument?: Instrument) => instrument && `${id}-${instrument.id}`

  // Brings the whole list on screen. A phone's keyboard covers the lower half, so there the field goes to the top.
  useEffect(() => {
    if (!open) return
    if (onPhone()) box.current?.scrollIntoView({ block: 'start' })
    else list.current?.scrollIntoView({ block: 'nearest' })
  }, [open])
  useEffect(() => {
    if (open) list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' })
  }, [open, active])

  const show = () => {
    if (open) return
    setSearch('')
    setActive(Math.max(INSTRUMENTS.findIndex((i) => i.id === value), 0))
  }
  const choose = (instrument?: Instrument) => {
    if (!instrument) return
    setSearch(null)
    if (onPhone()) box.current?.querySelector('input')?.blur() // puts the keyboard away, which covers the buttons below
    if (instrument.id !== value) onChange(instrument.id)
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (open) setActive(Math.min(Math.max(active + (event.key === 'ArrowDown' ? 1 : -1), 0), found.length - 1))
      else show()
    } else if (event.key === 'Enter' && open) choose(found[active])
    else if (event.key === 'Escape' && open) setSearch(null)
    else return
    event.preventDefault()
  }

  return (
    <div ref={box} className="relative scroll-mt-[calc(1rem+env(safe-area-inset-top))]">
      <label className="label" htmlFor={id}>{label}</label>
      <input
        id={id}
        className="field picker"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={open ? optionId(found[active]) : undefined}
        aria-describedby={hint ? `${id}-hint` : undefined}
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        required={required}
        placeholder={open ? instrumentOf(value)?.name ?? 'Type to search' : 'Choose an instrument'}
        value={search ?? instrumentOf(value)?.name ?? ''}
        onChange={(event) => {
          setSearch(event.target.value)
          setActive(0)
        }}
        onFocus={show}
        onClick={show}
        onBlur={() => setSearch(null)}
        onKeyDown={onKeyDown}
      />
      {open && (
        <div
          ref={list}
          id={`${id}-list`}
          role="listbox"
          aria-label={label}
          className="inset-x-0 z-20 mt-1 max-h-72 scroll-mb-4 overflow-y-auto sm:absolute rounded border border-line bg-sheet py-1 shadow-sheet"
          onMouseDown={(event) => event.preventDefault()} // keeps the field focused, so a tap counts before the list closes
        >
          {!found.length && <p className="px-3.5 py-2.5 text-ink-soft">No instrument matches “{search}”.</p>}
          {families.map((family) => (
            <div key={family} role="group" aria-label={family}>
              {family !== 'Concert pitch' && (
                <p aria-hidden className="px-3.5 pb-1 pt-3 text-[0.9375rem] font-semibold text-ink-soft">{family}</p>
              )}
              {found.filter((i) => i.family === family).map((instrument) => {
                const chosen = instrument === found[active]
                return (
                  <div
                    key={instrument.id}
                    id={optionId(instrument)}
                    role="option"
                    aria-selected={chosen}
                    className={`flex min-h-[44px] cursor-pointer items-center px-3.5 ${chosen ? 'bg-brass-pale' : 'hover:bg-paper'} ${instrument.id === value ? 'font-semibold' : ''}`}
                    onClick={() => choose(instrument)}
                  >
                    {instrument.name}
                  </div>
                )
              })}
            </div>
          ))}
        </div>
      )}
      {hint && <p id={`${id}-hint`} className="hint">{hint}</p>}
    </div>
  )
}
