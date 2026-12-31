import { lazy, Suspense, type ReactNode } from 'react'
import { createBrowserRouter, Navigate, useLocation } from 'react-router-dom'
import { Layout } from './components/Layout'
import { useSession } from './lib/session'
import { Account } from './pages/Account'
import { Broken, NotFound } from './pages/Errors'
import { Home } from './pages/Home'
import { Scan } from './pages/Scan'
import { Scores } from './pages/Scores'
import { SignIn, SignUp } from './pages/Sign'

// These two bring in the PDF reader and the listening engine, so they load when opened.
const Score = lazy(() => import('./pages/Score'))
const Transcribe = lazy(() => import('./pages/Transcribe'))

function Offline() {
  const start = useSession((s) => s.start)
  return (
    <div className="max-w-prose">
      <h1>The server cannot be reached</h1>
      <p className="mt-3">Your scores are kept there. Check your connection and try again. Transcribe works without it.</p>
      <button className="btn btn-primary mt-6" onClick={start}>
        Try again
      </button>
    </div>
  )
}

/** Shows a page to signed-in players, and sends everyone else to sign in and back again. */
function Private({ children }: { children: ReactNode }) {
  const status = useSession((s) => s.status)
  const { pathname } = useLocation()
  if (status === 'loading') return <p className="text-ink-soft">Opening your scores…</p>
  if (status === 'offline') return <Offline />
  if (status === 'out') return <Navigate to="/sign-in" state={{ from: pathname }} replace />
  return children
}

const opening = <p className="text-ink-soft">Opening…</p>

function Start() {
  const status = useSession((s) => s.status)
  return status === 'out' ? <Home /> : <Private><Scores /></Private>
}

export const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: <Broken />,
    children: [
      { path: '/', element: <Start /> },
      { path: '/scan', element: <Private><Scan /></Private> },
      { path: '/scores/:id', element: <Private><Suspense fallback={opening}><Score /></Suspense></Private> },
      { path: '/transcribe', element: <Suspense fallback={opening}><Transcribe /></Suspense> },
      { path: '/account', element: <Private><Account /></Private> },
      { path: '/sign-in', element: <SignIn /> },
      { path: '/sign-up', element: <SignUp /> },
      { path: '*', element: <NotFound /> },
    ],
  },
])
