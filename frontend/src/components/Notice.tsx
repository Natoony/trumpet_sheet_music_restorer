import type { ReactNode } from 'react'

/** A problem to read now, or something to be careful about. */
export function Notice({ tone = 'danger', children }: { tone?: 'danger' | 'caution'; children: ReactNode }) {
  const colors = tone === 'danger' ? 'bg-danger text-danger-ink' : 'bg-caution text-caution-ink'
  return (
    <div role={tone === 'danger' ? 'alert' : 'status'} className={`rounded px-4 py-3 leading-snug ${colors}`}>
      {children}
    </div>
  )
}

export const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : 'Something went wrong. Try again.'
