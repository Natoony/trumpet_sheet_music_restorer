import { cn } from '../../lib/utils'

interface ProgressRingProps {
  progress: number
  size?: number
  strokeWidth?: number
  className?: string
  showPercentage?: boolean
  status?: 'pending' | 'processing' | 'completed' | 'failed'
}

const STEPS = [
  { key: 'queued', label: 'Queued', weight: 5 },
  { key: 'load', label: 'Loading', weight: 10 },
  { key: 'preprocess', label: 'Restoring', weight: 30 },
  { key: 'omr', label: 'Reading', weight: 30 },
  { key: 'reconstruct', label: 'Rebuilding', weight: 15 },
  { key: 'engrave', label: 'Engraving', weight: 10 },
  { key: 'completed', label: 'Complete', weight: 0 },
]

export function ProgressRing({
  progress,
  size = 80,
  strokeWidth = 6,
  className,
  showPercentage = true,
  status = 'processing',
}: ProgressRingProps) {
  const radius = (size - strokeWidth) / 2
  const circumference = 2 * Math.PI * radius
  const offset = circumference * (1 - progress / 100)

  const statusColors = {
    pending: 'text-ink-soft',
    processing: 'text-brass',
    completed: 'text-green-600',
    failed: 'text-red-600',
  }

  return (
    <div className={cn('progress-ring relative inline-flex items-center justify-center', className)}>
      <svg width={size} height={size} className="transform -rotate-90">
        <circle
          className="progress-ring__circle progress-ring__circle-bg"
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={strokeWidth}
          stroke="currentColor"
          style={{ color: 'var(--color-line)' }}
        />
        <circle
          className="progress-ring__circle progress-ring__circle-progress"
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={strokeWidth}
          stroke="currentColor"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          style={{
            color: status === 'failed' ? 'var(--color-error-text)' : 'var(--color-brass)',
            transition: 'stroke-dashoffset 0.5s ease-out',
          }}
        />
      </svg>
      {showPercentage && (
        <span className={cn('absolute inset-0 flex items-center justify-center font-semibold', statusColors[status])}>
          {progress < 100 ? `${progress}%` : '✓'}
        </span>
      )}
    </div>
  )
}

interface StepTimelineProps {
  currentStep?: string
  stepsCompleted?: string[]
  className?: string
}

export function StepTimeline({ currentStep, stepsCompleted = [], className }: StepTimelineProps) {
  const completedSet = new Set(stepsCompleted)

  return (
    <div className={cn('space-y-4', className)}>
      {STEPS.map((step, index) => {
        const isCompleted = completedSet.has(step.key)
        const isCurrent = step.key === currentStep
        const isLast = index === STEPS.length - 1

        return (
          <div key={step.key} className="flex items-start gap-3">
            <div className="relative flex flex-col items-center">
              <div
                className={cn(
                  'w-8 h-8 rounded-full flex items-center justify-center text-sm font-semibold transition-all duration-300',
                  isCompleted ? 'bg-brass text-paper-2' : isCurrent ? 'bg-brass/20 text-brass ring-2 ring-brass' : 'bg-line text-ink-soft/50'
                )}
              >
                {isCompleted && (
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                  </svg>
                )}
                {!isCompleted && !isCurrent && index + 1}
              </div>
              {!isLast && (
                <div
                  className={cn(
                    'w-0.5 flex-1 mt-1 transition-colors',
                    isCompleted ? 'bg-brass' : 'bg-line'
                  )}
                />
              )}
            </div>
            <div className="flex-1 pt-1">
              <p className={cn('font-medium text-sm', isCurrent ? 'text-ink' : 'text-ink-soft')}>
                {step.label}
              </p>
              {isCurrent && (
                <p className="text-xs text-brass mt-0.5 animate-pulse-soft">In progress...</p>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}