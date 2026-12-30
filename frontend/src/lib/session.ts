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

// Only says that a session cookie probably exists, so visitors do not start with a failed request.
const HINT = 'trumpet-signed-in'

interface Session {
  status: 'loading' | 'in' | 'out' | 'offline'
  user: User | null
  start: () => Promise<void>
  signIn: (email: string, password: string, remember: boolean) => Promise<void>
  signUp: (email: string, password: string, name: string) => Promise<void>
  signOut: () => Promise<void>
  deleteAccount: () => Promise<void>
}

export const useSession = create<Session>((set, get) => {
  const enter = async () => {
    const user = await server.api<User>('/users/me')
    localStorage.setItem(HINT, '1')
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
        const known = isNative ? await nativeSession.get() : localStorage.getItem(HINT)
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

    signIn: async (email, password, remember) => {
      await server.signIn(email, password, remember)
      await enter()
    },

    signUp: async (email, password, name) => {
      await server.api('/auth/register', { method: 'POST', json: { email, password, full_name: name || null } })
      await get().signIn(email, password, true)
    },

    signOut: async () => {
      try {
        await server.signOut()
      } finally {
        leave()
      }
    },

    deleteAccount: async () => {
      await server.api('/users/me', { method: 'DELETE' })
      await server.forgetSession()
      leave()
    },
  }
})
