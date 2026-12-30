import { useEffect, useCallback, useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from './useAuth'
import { useJobStore } from '../store'

export function useKeyboardShortcuts() {
  const navigate = useNavigate()
  const location = useLocation()
  const { isAuthenticated } = useAuth()

  const handleKeyDown = useCallback((event: KeyboardEvent) => {
    const target = event.target as HTMLElement
    if (
      target.tagName === 'INPUT' ||
      target.tagName === 'TEXTAREA' ||
      target.tagName === 'SELECT' ||
      target.isContentEditable
    ) {
      return
    }

    if ((event.metaKey || event.ctrlKey) && event.key === 'u') {
      event.preventDefault()
      if (isAuthenticated) {
        navigate('/upload')
      }
    }

    if ((event.metaKey || event.ctrlKey) && event.key === 'l') {
      event.preventDefault()
      if (isAuthenticated) {
        navigate('/library')
      }
    }

    if ((event.metaKey || event.ctrlKey) && event.key === 's') {
      event.preventDefault()
      if (isAuthenticated && location.pathname === '/settings') {
        const saveButton = document.querySelector('button:has-text("Save Changes")') as HTMLButtonElement
        saveButton?.click()
      }
    }

    if (event.key === 'Escape') {
      const modals = document.querySelectorAll('[role="dialog"], .fixed.inset-0')
      modals.forEach(modal => {
        const closeButton = modal.querySelector('button[aria-label="Close"]') as HTMLButtonElement
        closeButton?.click()
      })
    }

    if (event.key === '?' && event.shiftKey) {
      event.preventDefault()
      console.log('Keyboard shortcuts help')
    }

    if (location.pathname.startsWith('/job/')) {
      const job = useJobStore.getState().currentJob
      if (job) {
        if (event.key === 'p') {
          event.preventDefault()
          window.open(`/job/${job.id}/download/pdf`, '_blank')
        }
        if (event.key === 'x') {
          event.preventDefault()
          window.open(`/job/${job.id}/download/xml`, '_blank')
        }
      }
    }
  }, [navigate, isAuthenticated, location.pathname])

  useEffect(() => {
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [handleKeyDown])

  return null
}

export function KeyboardShortcutsHelp() {
  const [open, setOpen] = useState(false)

  return (
    <button
      className="btn-ghost btn-icon-sm"
      onClick={() => setOpen(!open)}
      aria-label="Keyboard shortcuts"
    >
      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
      </svg>
    </button>
  )
}

export function useGlobalKeyboardShortcuts() {
  const navigate = useNavigate()
  const location = useLocation()
  const { isAuthenticated } = useAuth()

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement
      if (
        target.tagName === 'INPUT' ||
        target.tagName === 'TEXTAREA' ||
        target.tagName === 'SELECT' ||
        target.isContentEditable
      ) {
        return
      }

      if ((event.metaKey || event.ctrlKey) && event.key === 'u') {
        event.preventDefault()
        if (isAuthenticated) navigate('/upload')
      }
      if ((event.metaKey || event.ctrlKey) && event.key === 'l') {
        event.preventDefault()
        if (isAuthenticated) navigate('/library')
      }
      if (event.key === 'Escape') {
        document.querySelectorAll('[role="dialog"], .fixed.inset-0').forEach(modal => {
          const closeButton = modal.querySelector('button[aria-label="Close"]') as HTMLButtonElement
          closeButton?.click()
        })
      }
      if (event.key === '?' && event.shiftKey) {
        event.preventDefault()
        console.log('Keyboard shortcuts help')
      }
      if (location.pathname.startsWith('/job/')) {
        const job = useJobStore.getState().currentJob
        if (job) {
          if (event.key === 'p') {
            event.preventDefault()
            window.open(`/job/${job.id}/download/pdf`, '_blank')
          }
          if (event.key === 'x') {
            event.preventDefault()
            window.open(`/job/${job.id}/download/xml`, '_blank')
          }
        }
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [navigate, isAuthenticated, location.pathname])

  return null
}