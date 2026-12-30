import { useRef, useEffect, useMemo } from 'react'
import { cn } from '../../lib/utils'

interface LogStreamProps {
  logs: string[]
  autoScroll?: boolean
  className?: string
  maxLines?: number
}

export function LogStream({ logs, autoScroll = true, className, maxLines = 500 }: LogStreamProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const shouldAutoScroll = useRef(autoScroll)

  useEffect(() => {
    shouldAutoScroll.current = autoScroll
  }, [autoScroll])

  useEffect(() => {
    if (shouldAutoScroll.current && containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [logs])

  const formattedLogs = useMemo(() => {
    const recentLogs = logs.slice(-maxLines)
    return recentLogs.map((log, index) => {
      let level: 'info' | 'warning' | 'error' | 'debug' = 'info'
      let message = log

      if (log.startsWith('[ERROR]')) {
        level = 'error'
        message = log.replace('[ERROR] ', '')
      } else if (log.startsWith('[WARNING]')) {
        level = 'warning'
        message = log.replace('[WARNING] ', '')
      } else if (log.startsWith('[DEBUG]')) {
        level = 'debug'
        message = log.replace('[DEBUG] ', '')
      } else if (log.startsWith('[INFO]')) {
        message = log.replace('[INFO] ', '')
      }

      return { id: index, level, message, raw: log }
    })
  }, [logs, maxLines])

  const levelStyles = {
    info: 'text-ink',
    warning: 'text-warning-text',
    error: 'text-error-text',
    debug: 'text-ink-soft/60',
  }

  return (
    <div
      ref={containerRef}
      className={cn(
        'font-mono text-sm bg-ink/95 text-paper-2 rounded-xl p-4 max-h-96 overflow-y-auto',
        className
      )}
      role="log"
      aria-live="polite"
      aria-label="Processing logs"
    >
      <div className="space-y-1">
        {formattedLogs.map((log) => (
          <div
            key={log.id}
            className={cn('flex gap-2 whitespace-pre-wrap break-words', levelStyles[log.level])}
          >
            <span className="text-ink-soft/50 shrink-0 font-mono">
              {new Date().toLocaleTimeString()}
            </span>
            <span className="font-semibold text-brass shrink-0">
              {log.level.toUpperCase().slice(0, 4)}
            </span>
            <span>{log.message}</span>
          </div>
        ))}
        {formattedLogs.length === 0 && (
          <div className="text-ink-soft/50 text-center py-8">
            No logs yet...
          </div>
        )}
      </div>
    </div>
  )
}