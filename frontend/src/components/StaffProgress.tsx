/** Progress as a note that crosses a staff. */
export function StaffProgress({ percent, label }: { percent: number; label: string }) {
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(percent)}
      className="relative h-[52px] pt-[22px]"
    >
      <div className="staff-rule" />
      <div className="absolute inset-y-0 left-0 right-[22px]">
        <svg
          viewBox="0 0 22 46"
          className="absolute top-0 h-[46px] w-[22px] text-brass transition-[left] duration-700 ease-out"
          style={{ left: `${percent}%` }}
          fill="currentColor"
          aria-hidden
        >
          <ellipse cx="8" cy="39" rx="7.4" ry="5.2" transform="rotate(-20 8 39)" />
          <path d="M13.4 5h1.8v32h-1.8z" />
        </svg>
      </div>
    </div>
  )
}
