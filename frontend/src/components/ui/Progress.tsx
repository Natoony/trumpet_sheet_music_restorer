import { HTMLAttributes, forwardRef } from 'react'
import { cn } from '../../lib/utils'

interface ProgressProps extends HTMLAttributes<HTMLDivElement> {
  value: number
  max?: number
  size?: 'sm' | 'md' | 'lg'
  showLabel?: boolean
  variant?: 'default' | 'ring' | 'gradient'
  color?: 'brass' | 'success' | 'warning' | 'error'
}

export const Progress = forwardRef<HTMLDivElement, ProgressProps>(
  ({ className, value, max = 100, size = 'md', showLabel = false, variant = 'default', color = 'brass', ...props }, ref) => {
    const percentage = Math.min(Math.max((value / max) * 100, 0), 100)

    const sizes = {
      sm: 'h-1.5',
      md: 'h-2.5',
      lg: 'h-4',
    }

    const colors = {
      brass: 'bg-brass',
      success: 'bg-green-500',
      warning: 'bg-amber-500',
      error: 'bg-red-500',
    }

    if (variant === 'ring') {
      const radius = size === 'sm' ? 20 : size === 'md' ? 28 : 36
      const strokeWidth = size === 'sm' ? 3 : size === 'md' ? 4 : 5
      const circumference = 2 * Math.PI * (radius - strokeWidth)

      return (
        <div ref={ref} className={cn('progress-ring', className)} {...props}>
          <svg width={radius * 2} height={radius * 2} className="progress-ring-svg">
            <circle
              className="progress-ring-bg"
              cx={radius}
              cy={radius}
              r={radius - strokeWidth}
              fill="none"
              strokeWidth={strokeWidth}
            />
            <circle
              className={cn('progress-ring-progress', colors[color])}
              cx={radius}
              cy={radius}
              r={radius - strokeWidth}
              fill="none"
              strokeWidth={strokeWidth}
              strokeDasharray={circumference}
              strokeDashoffset={circumference * (1 - percentage / 100)}
              strokeLinecap="round"
              style={{ transition: 'stroke-dashoffset 0.5s ease-out' }}
            />
          </svg>
          {showLabel && (
            <span className="absolute inset-0 flex items-center justify-center font-semibold text-sm text-ink">
              {Math.round(percentage)}%
            </span>
          )}
        </div>
      )
    }

    const gradientColors = {
      brass: 'from-brass via-brass-light to-brass',
      success: 'from-green-500 via-green-400 to-green-500',
      warning: 'from-amber-500 via-amber-400 to-amber-500',
      error: 'from-red-500 via-red-400 to-red-500',
    }

    return (
      <div ref={ref} className={cn('progress-bar', sizes[size], className)} {...props}>
        <div
          className={cn(
            'progress-bar-fill rounded-full transition-all duration-700 ease-out',
            variant === 'gradient' ? gradientColors[color] : colors[color]
          )}
          style={{ width: `${percentage}%` }}
          role="progressbar"
          aria-valuenow={value}
          aria-valuemin={0}
          aria-valuemax={max}
        />
        {showLabel && (
          <span className="absolute inset-0 flex items-center justify-center text-xs font-semibold text-ink">
            {Math.round(percentage)}%
          </span>
        )}
      </div>
    )
  }
)
Progress.displayName = 'Progress'