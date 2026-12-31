import { useEffect } from 'react'
import { AudioLines, CircleUser, Music, ScanLine, type LucideIcon } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useSession } from '../lib/session'

const TABS: { to: string; label: string; icon: LucideIcon }[] = [
  { to: '/', label: 'Scores', icon: Music },
  { to: '/scan', label: 'Scan', icon: ScanLine },
  { to: '/transcribe', label: 'Transcribe', icon: AudioLines },
  { to: '/account', label: 'Account', icon: CircleUser },
]

export function Layout() {
  const status = useSession((s) => s.status)
  const { pathname } = useLocation()
  const signedOut = status === 'out'

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  // An open score belongs to Scores.
  const isCurrent = (to: string, isActive: boolean) => isActive || (to === '/' && pathname.startsWith('/scores/'))
  const headerLink = ({ isActive }: { isActive: boolean }) =>
    `inline-flex min-h-[44px] items-center whitespace-nowrap border-b-2 px-1 font-semibold ${
      isActive ? 'border-brass text-ink' : 'border-transparent text-ink-soft hover:text-ink'
    }`

  return (
    <div className="flex min-h-dvh flex-col pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]">
      <a href="#main" className="btn btn-primary absolute left-4 top-4 z-20 -translate-y-24 focus:translate-y-0">
        Skip to content
      </a>
      <header className="border-b border-line pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex min-h-[60px] max-w-[960px] items-center justify-between gap-3 px-4 sm:px-6">
          <Link to="/" className="inline-flex min-h-[44px] items-center font-serif font-semibold leading-tight sm:text-lg">
            Sheet Music Restorer
          </Link>
          {signedOut ? (
            <nav aria-label="Main" className="-mr-1 flex items-center gap-3 sm:gap-6">
              <NavLink to="/transcribe" className={headerLink}>Transcribe</NavLink>
              <NavLink to="/sign-in" className={headerLink}>Sign in</NavLink>
            </nav>
          ) : (
            <nav aria-label="Main" className="-mr-1 hidden items-center gap-6 sm:flex">
              {TABS.map((tab) => (
                <NavLink key={tab.to} to={tab.to} className={({ isActive }) => headerLink({ isActive: isCurrent(tab.to, isActive) })}>{tab.label}</NavLink>
              ))}
            </nav>
          )}
        </div>
      </header>

      <main id="main" className={`mx-auto w-full max-w-[960px] flex-1 px-4 py-8 sm:px-6 sm:py-12 ${signedOut ? '' : 'pb-[calc(8.5rem+env(safe-area-inset-bottom))] sm:pb-12'}`}>
        <Outlet />
      </main>

      {!signedOut && (
        <nav
          aria-label="Main"
          className="tabbar fixed inset-x-0 bottom-0 z-10 border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] sm:hidden"
        >
          <div className="flex">
            {TABS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `flex min-h-[56px] flex-1 flex-col items-center justify-center gap-0.5 text-[0.8125rem] font-semibold ${
                    isCurrent(to, isActive) ? 'text-brass-deep' : 'text-ink-soft'
                  }`
                }
              >
                <Icon size={22} strokeWidth={1.75} aria-hidden />
                {label}
              </NavLink>
            ))}
          </div>
        </nav>
      )}
    </div>
  )
}
