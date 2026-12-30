import { useEffect, useMemo, useRef, useState } from 'react'
import { render } from '../lib/scribe/render.js'
import type { ScoreEvent, ScoreSettings } from '../lib/scribe/types'

const NARROWEST = 330 // below this a bar of quavers no longer fits on a line
const WIDEST = 820

interface Props {
  events: ScoreEvent[]
  settings: Omit<ScoreSettings, 'title'>
  selected?: number
  onSelect?: (index: number) => void
  /** Draws at least this wide and shrinks to fit, to get more bars on a line. */
  narrowest?: number
}

/** Draws a score to fit the space it is given. */
export function ScoreView({ events, settings, selected = -1, onSelect, narrowest = NARROWEST }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    observer.observe(box.current!)
    return () => observer.disconnect()
  }, [])

  const html = useMemo(
    () => (width ? render(events, { ...settings, selected, width: Math.min(Math.max(width, narrowest), WIDEST) }) : ''),
    [events, settings, selected, width, narrowest],
  )

  return (
    <div
      ref={box}
      className="score min-h-[120px]"
      onClick={(event) => {
        const note = (event.target as Element).closest<SVGElement>('[data-i]')
        if (note) onSelect?.(Number(note.dataset.i))
      }}
      // Safe: the renderer only writes numbers and its own fixed text into the markup.
      dangerouslySetInnerHTML={{ __html: html }}
    />
  )
}
