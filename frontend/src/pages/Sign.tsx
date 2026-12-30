import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { Check, Field } from '../components/Fields'
import { messageOf, Notice } from '../components/Notice'
import { useSession } from '../lib/session'

/** Runs a form's action, and keeps what to show while it runs or when it fails. */
function useSubmit(action: (form: FormData) => Promise<void>) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await action(new FormData(event.currentTarget))
    } catch (problem) {
      setError(messageOf(problem))
      setBusy(false)
    }
  }
  return { busy, error, onSubmit }
}

const text = (form: FormData, name: string) => String(form.get(name) ?? '')

/** Where the player was heading before they were asked to sign in. */
function useDestination() {
  const { state } = useLocation()
  return { state, to: (state as { from?: string } | null)?.from ?? '/' }
}

export function SignIn() {
  const { status, signIn } = useSession()
  const { state, to } = useDestination()
  const { busy, error, onSubmit } = useSubmit((form) =>
    signIn(text(form, 'email').trim(), text(form, 'password'), form.has('remember')),
  )
  if (status === 'in') return <Navigate to={to} replace />

  return (
    <div className="max-w-[420px]">
      <h1>Sign in</h1>
      <form onSubmit={onSubmit} className="mt-6 space-y-5">
        {error && <Notice>{error}</Notice>}
        <Field label="Email" name="email" type="email" autoComplete="email" autoCapitalize="none" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        <Check label="Keep me signed in on this device" name="remember" defaultChecked />
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <p className="mt-6">New here? <Link className="link" to="/sign-up" state={state}>Create an account</Link></p>
    </div>
  )
}

export function SignUp() {
  const { status, signUp } = useSession()
  const { state, to } = useDestination()
  const { busy, error, onSubmit } = useSubmit((form) =>
    signUp(text(form, 'email').trim(), text(form, 'password'), text(form, 'name').trim()),
  )
  if (status === 'in') return <Navigate to={to} replace />

  return (
    <div className="max-w-[420px]">
      <h1>Create an account</h1>
      <p className="mt-3 text-ink-soft">It keeps your scores together and lets the server read your pages.</p>
      <form onSubmit={onSubmit} className="mt-6 space-y-5">
        {error && <Notice>{error}</Notice>}
        <Field label="Name (optional)" name="name" autoComplete="name" maxLength={255} />
        <Field label="Email" name="email" type="email" autoComplete="email" autoCapitalize="none" required />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={12}
          maxLength={128}
          required
          hint="At least 12 characters, with a capital, a small letter, a number and a symbol. It cannot be reset yet, so keep it somewhere safe."
        />
        <button className="btn btn-primary w-full" disabled={busy}>{busy ? 'Creating your account…' : 'Create account'}</button>
      </form>
      <p className="mt-6">Already have one? <Link className="link" to="/sign-in" state={state}>Sign in</Link></p>
    </div>
  )
}
