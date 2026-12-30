import { Link } from 'react-router-dom'

export function NotFound() {
  return (
    <>
      <h1>There is nothing here</h1>
      <p className="mt-3">The page may have moved. <Link className="link" to="/">Go to the start</Link></p>
    </>
  )
}

export function Broken() {
  return (
    <main className="mx-auto max-w-prose px-6 py-16" role="alert">
      <h1>This page stopped working</h1>
      <p className="mt-3">Your saved scores are safe. Reloading usually fixes it.</p>
      <button className="btn btn-primary mt-6" onClick={() => window.location.assign('/')}>Reload</button>
    </main>
  )
}
