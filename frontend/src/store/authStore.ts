import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'
import type { UserProfile, SubscriptionInfo } from '../lib/api'

interface AuthState {
  user: UserProfile | null
  accessToken: string | null
  refreshToken: string | null
  subscription: SubscriptionInfo | null
  isAuthenticated: boolean
  isLoading: boolean

  // Actions
  setTokens: (access: string, refresh: string) => void
  setUser: (user: UserProfile) => void
  setSubscription: (sub: SubscriptionInfo) => void
  logout: () => void
  setLoading: (loading: boolean) => void
  updateUser: (updates: Partial<UserProfile>) => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      subscription: null,
      isAuthenticated: false,
      isLoading: true,

      setTokens: (access, refresh) =>
        set({
          accessToken: access,
          refreshToken: refresh,
          isAuthenticated: true,
        }),

      setUser: (user) =>
        set({ user, isAuthenticated: true, isLoading: false }),

      setSubscription: (subscription) =>
        set({ subscription }),

      logout: () =>
        set({
          user: null,
          accessToken: null,
          refreshToken: null,
          subscription: null,
          isAuthenticated: false,
        }),

      setLoading: (isLoading) =>
        set({ isLoading }),

      updateUser: (updates) =>
        set((state) => ({
          user: state.user ? { ...state.user, ...updates } : null,
        })),
    }),
    {
      name: 'auth-storage',
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        user: state.user,
        subscription: state.subscription,
        isAuthenticated: state.isAuthenticated,
      }),
    }
  )
)

// Selector hooks
export const getAuthStore = () => useAuthStore.getState()
export const useAccessToken = () => useAuthStore((s) => s.accessToken)
export const useUser = () => useAuthStore((s) => s.user)
export const useIsAuthenticated = () => useAuthStore((s) => s.isAuthenticated)
export const useSubscription = () => useAuthStore((s) => s.subscription)