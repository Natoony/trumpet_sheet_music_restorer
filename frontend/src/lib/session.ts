import { create } from 'zustand'
import { QueryClient } from '@tanstack/react-query'
import * as server from './api'
import { ApiError, type User } from './api'
import { isNative, nativeSession } from './platform'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
})

// Which player this browser is signed in as. It holds no secret: the session itself is in a cookie.
// It saves visitors a failed request, and tells other tabs when the player changes.
const HINT = 'trumpet-signed-in'

// Earlier versions kept their tokens here, where any script on the page could read them.
localStorage.removeItem('auth-storage')

interface Session {
  status: 'loading' | 'in' | 'out' | 'offline'
  user: User | null
  start: () => Promise<void>
  signIn: (email: string, password: string) => Promise<void>
  signUp: (email: string, password: string, name: string) => Promise<void>
  signOut: () => Promise<void>
  deleteAccount: () => Promise<void>
}

// All tabs share one cookie, so a tab left open would otherwise act as the wrong player.
window.addEventListener('storage', (event) => {
  if (event.key === HINT && event.oldValue !== event.newValue) window.location.reload()
})

export const useSession = create<Session>((set, get) => {
  const enter = async () => {
    const user = await server.api<User>('/users/me')
    localStorage.setItem(HINT, String(user.id))
    set({ user, status: 'in' })
  }
  const leave = () => {
    localStorage.removeItem(HINT)
    queryClient.clear()
    set({ user: null, status: 'out' })
  }

  return {
    status: 'loading',
    user: null,

    start: async () => {
      set({ status: 'loading' })
      try {
        const known = isNative ? await nativeSession.get().catch(() => null) : localStorage.getItem(HINT)
        if (!known) return leave()
        await server.refreshSession()
        await enter()
      } catch (error) {
        const refused = error instanceof ApiError && error.status === 401
        if (!refused) return set({ status: 'offline' })
        await server.forgetSession()
        leave()
      }
    },

    signIn: async (email, password) => {
      await server.signIn(email, password)
      await enter()
    },

    signUp: async (email, password, name) => {
      await server.api('/auth/register', { method: 'POST', json: { email, password, full_name: name || null } })
      await get().signIn(email, password)
    },

    signOut: async () => {
      // Only once the server agrees: until then the session would still work on this device.
      await server.signOut()
      leave()
    },

    deleteAccount: async () => {
      await server.api('/users/me', { method: 'DELETE' })
      await server.forgetSession()
      leave()
    },
  }
})
