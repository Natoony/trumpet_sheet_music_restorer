import { useCallback, useEffect } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuthStore, getAuthStore } from '../store'

export function useAuth() {
  const { user, isAuthenticated, isLoading, setUser, setTokens, logout, setLoading } = useAuthStore()
  const navigate = useNavigate()
  const location = useLocation()

  const login = useCallback(async (email: string, password: string, rememberMe = false) => {
    const data = await api.login(email, password, rememberMe)
    setTokens(data.access_token, data.refresh_token)
    const userData = await api.getProfile()
    setUser(userData)
    navigate('/')
  }, [setTokens, setUser, navigate])

  const register = useCallback(async (email: string, password: string, fullName?: string) => {
    await api.register({ email, password, full_name: fullName })
    const data = await api.login(email, password)
    setTokens(data.access_token, data.refresh_token)
    const userData = await api.getProfile()
    setUser(userData)
    navigate('/')
  }, [setTokens, setUser, navigate])

  const handleLogout = useCallback(() => {
    api.logout().catch(console.error)
    logout()
    navigate('/login')
  }, [logout, navigate])

  const refreshUser = useCallback(async () => {
    if (!isAuthenticated) return
    try {
      setLoading(true)
      const userData = await api.getProfile()
      setUser(userData)
      const subData = await api.getSubscription()
      getAuthStore().setSubscription(subData)
    } catch (e) {
      console.error('Failed to refresh user:', e)
      handleLogout()
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated, setUser, setLoading, handleLogout])

  // Initialize auth on mount
  useEffect(() => {
    const initAuth = async () => {
      const { accessToken, isAuthenticated: storedAuth } = getAuthStore()
      if (storedAuth && accessToken) {
        try {
          setLoading(true)
          const userData = await api.getProfile()
          setUser(userData)
          const subData = await api.getSubscription()
          getAuthStore().setSubscription(subData)
        } catch (e) {
          console.error('Auth initialization failed:', e)
          getAuthStore().logout()
        } finally {
          setLoading(false)
        }
      } else {
        setLoading(false)
      }
    }

    initAuth()
  }, [setUser, setLoading])

  // Protect routes
  useEffect(() => {
    const publicPaths = ['/login', '/register', '/forgot-password', '/reset-password', '/verify-email']
    const isPublic = publicPaths.some((p) => location.pathname.startsWith(p))

    if (!isPublic && !isAuthenticated && !isLoading) {
      navigate('/login', { state: { from: location.pathname } })
    }

    if (isPublic && isAuthenticated) {
      navigate('/')
    }
  }, [isAuthenticated, isLoading, location.pathname, navigate])

  return {
    user,
    isAuthenticated,
    isLoading,
    login,
    register,
    logout: handleLogout,
    refreshUser,
  }
}

export function useRequireAuth() {
  const { isAuthenticated, isLoading, user } = useAuth()
  const navigate = useNavigate()

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      navigate('/login', { replace: true })
    }
  }, [isAuthenticated, isLoading, navigate])

  return { isAuthenticated, isLoading, user }
}