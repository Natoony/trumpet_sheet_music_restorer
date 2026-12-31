import { useState, type FormEvent } from 'react'
import { Field } from '../components/Fields'
import { messageOf, Notice } from '../components/Notice'
import { useSession } from '../lib/session'

export function Account() {
  const { user, signOut, deleteAccount } = useSession()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!user) return null

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (problem) {
      setError(messageOf(problem))
      setBusy(false)
    }
  }
  const confirmDelete = (event: FormEvent) => {
    event.preventDefault()
    void run(deleteAccount)
  }

  return (
    <div className="max-w-[560px]">
      <h1>Account</h1>
      <p className="mt-4 break-words">
        {user.full_name && <span className="block font-semibold">{user.full_name}</span>}
        {user.email}
      </p>
      <p className="mt-3 text-ink-soft">
        {user.usage_today} of {user.usage_limit} uploads used today. Transcribe does not count.
      </p>
      {error && <div className="mt-5"><Notice>{error}</Notice></div>}
      <button className="btn btn-secondary mt-6" disabled={busy} onClick={() => run(signOut)}>Sign out</button>

      <div className="staff-rule my-10" aria-hidden />

      <h2>Delete your account</h2>
      <p className="mt-2 max-w-prose">
        This removes your account and every page, recording and score you uploaded. It cannot be undone.
      </p>
      {asking ? (
        <form onSubmit={confirmDelete} className="mt-5 space-y-4">
          <Field label={`Type ${user.email} to confirm`} type="email" autoCapitalize="none" autoComplete="off" required pattern={user.email.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')} />
          <div className="flex flex-wrap gap-3">
            <button className="btn border-danger-ink text-danger-ink hover:bg-danger" disabled={busy}>Delete everything</button>
            <button type="button" className="btn btn-quiet" onClick={() => setAsking(false)}>Keep my account</button>
          </div>
        </form>
      ) : (
        <button className="btn mt-5 border-danger-ink text-danger-ink hover:bg-danger" onClick={() => setAsking(true)}>Delete account</button>
      )}

      <p className="mt-10 text-[0.9375rem] text-ink-soft">Instrument sounds: FluidR3 by Frank Wen, under the MIT licence.</p>
      <p className="mt-3 text-[0.9375rem] text-ink-soft">
        This product includes software developed by KobiMusic:{' '}
        <a className="link" href="https://github.com/kobimusic/copisteria" target="_blank" rel="noreferrer">copisteria</a>, under the Apache License 2.0.
      </p>
    </div>
  )
}
