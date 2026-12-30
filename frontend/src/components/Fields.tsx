import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from 'react'

interface Common {
  label: string
  hint?: ReactNode
}

export function Field({ label, hint, ...input }: Common & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId()
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      <input id={id} className="field" aria-describedby={hint ? `${id}-hint` : undefined} {...input} />
      {hint && <p id={`${id}-hint`} className="hint">{hint}</p>}
    </div>
  )
}

export function Choice({
  label, hint, options, ...select
}: Common & { options: readonly (readonly [value: string | number, text: string])[] } & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId()
  return (
    <div>
      <label className="label" htmlFor={id}>{label}</label>
      <select id={id} className="field" aria-describedby={hint ? `${id}-hint` : undefined} {...select}>
        {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
      {hint && <p id={`${id}-hint`} className="hint">{hint}</p>}
    </div>
  )
}

export function Check({ label, hint, ...input }: Common & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="check">
      <input type="checkbox" {...input} />
      <span>
        <span className="block leading-snug">{label}</span>
        {hint && <span className="block text-[0.9375rem] leading-snug text-ink-soft">{hint}</span>}
      </span>
    </label>
  )
}
