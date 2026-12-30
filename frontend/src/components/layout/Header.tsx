import { Link, useLocation } from 'react-router-dom'
import { Menu, X, Music, User, LogOut, Settings, FolderOpen, Crown, Mic } from 'lucide-react'
import { useState } from 'react'
import { cn } from '../../lib/utils'
import { Button } from '../ui'
import { useAuth } from '../../hooks'
import { KeyboardShortcutsHelp } from '../../hooks'

export function Header() {
  const { user: currentUser, isAuthenticated, logout } = useAuth()
  const location = useLocation()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)

  const navLinks = [
    { href: '/', label: 'Home', icon: Music },
    { href: '/upload', label: 'Restore' },
    { href: '/transcribe', label: 'Transcribe', icon: Mic },
    { href: '/library', label: 'Library' },
  ]

  return (
    <header className="sticky top-0 z-50 bg-paper/95 backdrop-blur-sm border-b border-line">
      <nav className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8" aria-label="Main navigation">
        <div className="flex h-16 items-center justify-between">
          {/* Logo */}
          <Link to="/" className="flex items-center gap-2" aria-label="Trumpet Sheet Music Restorer Home">
            <Music className="w-8 h-8 text-brass" />
            <span className="font-serif text-xl font-semibold text-ink hidden sm:block">
              Trumpet Restorer
            </span>
          </Link>

          {/* Desktop Navigation */}
          <div className="hidden md:flex md:items-center md:gap-6">
            {navLinks.map((link) => (
              <Link
                key={link.href}
                to={link.href}
                className={cn(
                  'flex items-center gap-2 font-medium text-sm transition-colors',
                  location.pathname === link.href
                    ? 'text-brass'
                    : 'text-ink-soft hover:text-ink'
                )}
              >
                {link.icon && <link.icon className="w-4 h-4" />}
                {link.label}
              </Link>
            ))}
          </div>

          {/* Desktop Actions */}
          <div className="hidden md:flex md:items-center md:gap-3">
            {isAuthenticated ? (
              <>
                <Link to="/library">
                  <Button variant="ghost" size="sm">
                    <FolderOpen className="w-4 h-4" />
                    <span className="hidden sm:inline">Library</span>
                  </Button>
                </Link>
                <Link to="/settings">
                  <Button variant="ghost" size="sm">
                    <Settings className="w-4 h-4" />
                    <span className="hidden sm:inline">Settings</span>
                  </Button>
                </Link>
                <KeyboardShortcutsHelp />
                <div className="relative">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setUserMenuOpen(!userMenuOpen)}
                    className="gap-1"
                  >
                    <User className="w-4 h-4" />
                    {currentUser?.full_name && <span className="hidden sm:inline">{currentUser.full_name}</span>}
                  </Button>

                  {userMenuOpen && (
                    <>
                      <div
                        className="fixed inset-0 z-40"
                        onClick={() => setUserMenuOpen(false)}
                        aria-hidden="true"
                      />
                      <div className="absolute right-0 mt-2 w-56 bg-paper-2 border border-line rounded-xl shadow-elevated py-2 z-50">
                        <div className="px-4 py-2 border-b border-line">
                          <p className="font-semibold text-ink text-sm">{currentUser?.full_name || currentUser?.email}</p>
                          <p className="text-xs text-ink-soft">{currentUser?.email}</p>
                          {currentUser!.tier !== 'free' && (
                            <span className="inline-flex items-center gap-1 mt-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-warning border-warning-border text-warning-text">
                              <Crown className="w-3 h-3" />
                              {currentUser!.tier.charAt(0).toUpperCase() + currentUser!.tier.slice(1)}
                            </span>
                          )}
                        </div>
                        <Link
                          to="/settings"
                          className="flex items-center gap-2 px-4 py-2 text-sm text-ink-soft hover:bg-line/30"
                          onClick={() => setUserMenuOpen(false)}
                        >
                          <Settings className="w-4 h-4" />
                          Settings
                        </Link>
                        <Link
                          to="/library"
                          className="flex items-center gap-2 px-4 py-2 text-sm text-ink-soft hover:bg-line/30"
                          onClick={() => setUserMenuOpen(false)}
                        >
                          <FolderOpen className="w-4 h-4" />
                          My Library
                        </Link>
                        <hr className="my-2 border-line" />
                        <button
                          onClick={() => {
                            logout()
                            setUserMenuOpen(false)
                          }}
                          className="flex items-center gap-2 w-full px-4 py-2 text-sm text-error-text hover:bg-error/20"
                        >
                          <LogOut className="w-4 h-4" />
                          Sign Out
                        </button>
                      </div>
                    </>
                  )}
                </div>
              </>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost" size="sm">Sign In</Button>
                </Link>
                <Link to="/register">
                  <Button variant="primary" size="sm">Get Started</Button>
                </Link>
              </>
            )}
          </div>

          {/* Mobile Menu Button */}
          <button
            className="md:hidden p-2 rounded-lg text-ink-soft hover:bg-line/30"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-menu"
            aria-label="Toggle menu"
          >
            {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>

        {/* Mobile Menu */}
        {mobileMenuOpen && (
          <div id="mobile-menu" className="md:hidden py-4 border-t border-line animate-slide-down">
            <div className="flex flex-col gap-2">
              {navLinks.map((link) => (
                <Link
                  key={link.href}
                  to={link.href}
                  className={cn(
                    'px-3 py-2 rounded-lg font-medium',
                    location.pathname === link.href
                      ? 'bg-brass/10 text-brass'
                      : 'text-ink-soft hover:bg-line/30'
                  )}
                  onClick={() => setMobileMenuOpen(false)}
                >
                  {link.label}
                </Link>
              ))}
              {isAuthenticated ? (
                <>
                  <hr className="border-line my-2" />
                  <Link
                    to="/library"
                    className="flex items-center gap-3 px-3 py-2 rounded-lg text-ink-soft hover:bg-line/30"
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    <FolderOpen className="w-5 h-5" />
                    Library
                  </Link>
                  <Link
                    to="/settings"
                    className="flex items-center gap-3 px-3 py-2 rounded-lg text-ink-soft hover:bg-line/30"
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    <Settings className="w-5 h-5" />
                    Settings
                  </Link>
                  <button
                    onClick={() => {
                      logout()
                      setMobileMenuOpen(false)
                    }}
                    className="flex items-center gap-3 px-3 py-2 rounded-lg text-error-text hover:bg-error/20"
                  >
                    <LogOut className="w-5 h-5" />
                    Sign Out
                  </button>
                </>
              ) : (
                <>
                  <hr className="border-line my-2" />
                  <Link
                    to="/login"
                    className="px-3 py-2 rounded-lg font-medium text-center text-ink-soft hover:bg-line/30"
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    Sign In
                  </Link>
                  <Link
                    to="/register"
                    className="px-3 py-2 rounded-lg font-medium text-center text-paper-2 bg-brass hover:bg-brass-deep"
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    Get Started
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </nav>
    </header>
  )
}