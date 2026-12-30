import { useRef, useState, useEffect } from 'react'
import { cn } from '../../lib/utils'

interface ComparisonSliderProps {
  beforeSrc: string
  afterSrc: string
  beforeLabel?: string
  afterLabel?: string
  className?: string
}

export function ComparisonSlider({
  beforeSrc,
  afterSrc,
  beforeLabel = 'Original',
  afterLabel = 'Restored',
  className,
}: ComparisonSliderProps) {
  const [position, setPosition] = useState(50)
  const [isDragging, setIsDragging] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  const handleMouseDown = (e: React.MouseEvent | React.TouchEvent) => {
    setIsDragging(true)
    const clientX = 'touches' in e ? e.touches[0].clientX : e.clientX
    handleMove(clientX)
  }

  const handleMove = (clientX: number) => {
    if (!containerRef.current) return
    const rect = containerRef.current.getBoundingClientRect()
    const newPosition = ((clientX - rect.left) / rect.width) * 100
    setPosition(Math.max(0, Math.min(100, newPosition)))
  }

  const handleMouseMove = (e: MouseEvent | TouchEvent) => {
    if (!isDragging) return
    const clientX = 'touches' in e ? e.touches[0].clientX : e.clientX
    handleMove(clientX)
  }

  const handleMouseUp = () => {
    setIsDragging(false)
  }

  useEffect(() => {
    if (isDragging) {
      window.addEventListener('mousemove', handleMouseMove)
      window.addEventListener('touchmove', handleMouseMove, { passive: true })
      window.addEventListener('mouseup', handleMouseUp)
      window.addEventListener('touchend', handleMouseUp)
    }
    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('touchmove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
      window.removeEventListener('touchend', handleMouseUp)
    }
  }, [isDragging])

  return (
    <div
      ref={containerRef}
      className={cn('relative overflow-hidden rounded-xl border border-line bg-ink', className)}
      onMouseDown={handleMouseDown}
      onTouchStart={handleMouseDown}
    >
      {/* Before image */}
      <div className="absolute inset-0 overflow-hidden" style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}>
        <img
          src={beforeSrc}
          alt={beforeLabel}
          className="w-full h-full object-cover"
        />
        <div className="absolute bottom-3 left-3 bg-ink/80 text-paper-2 px-3 py-1 rounded-lg text-sm font-medium">
          {beforeLabel}
        </div>
      </div>

      {/* After image */}
      <div className="absolute inset-0 overflow-hidden" style={{ clipPath: `inset(0 0 0 ${position}%)` }}>
        <img
          src={afterSrc}
          alt={afterLabel}
          className="w-full h-full object-cover"
        />
        <div className="absolute bottom-3 right-3 bg-brass text-paper-2 px-3 py-1 rounded-lg text-sm font-medium">
          {afterLabel}
        </div>
      </div>

      {/* Slider handle */}
      <div
        className={cn(
          'absolute top-0 bottom-0 w-1 bg-brass pointer-events-none transition-opacity',
          isDragging ? 'opacity-100' : 'opacity-70'
        )}
        style={{ left: `${position}%`, transform: 'translateX(-50%)' }}
      >
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-6 h-6 rounded-full bg-white border-2 border-brass flex items-center justify-center shadow-lg">
          <div className="w-1 h-6 bg-brass rounded" />
        </div>
      </div>

      {/* Labels */}
      <div className="absolute top-3 left-3 right-3 flex justify-between pointer-events-none">
        <span className="bg-ink/80 text-paper-2 px-3 py-1 rounded-lg text-sm font-medium">
          {beforeLabel}
        </span>
        <span className="bg-brass text-paper-2 px-3 py-1 rounded-lg text-sm font-medium">
          {afterLabel}
        </span>
      </div>

      {/* Instruction */}
      <div className="absolute bottom-3 left-1/2 -translate-x-1/2 text-xs text-paper-2/70 bg-ink/60 px-3 py-1 rounded-full pointer-events-none">
        Drag to compare
      </div>
    </div>
  )
}