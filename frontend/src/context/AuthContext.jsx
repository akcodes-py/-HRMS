import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import authApi from '../api/authApi'
import { tokenStore } from '../api/axios'
import { clearCache } from '../lib/bootCache'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => tokenStore.getUser())
  const [loading, setLoading] = useState(() => Boolean(tokenStore.getAccess()))

  const bootstrap = useCallback(async () => {
    if (!tokenStore.getAccess()) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const { data } = await authApi.me()
      setUser(data)
      tokenStore.setUser(data)
    } catch {
      tokenStore.clear()
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    bootstrap()
  }, [bootstrap])

  const login = useCallback(async (credentials) => {
    const { data } = await authApi.login(credentials)
    clearCache()
    tokenStore.setTokens({ access: data.access, refresh: data.refresh })
    tokenStore.setUser(data.user)
    setUser(data.user)
    return data.user
  }, [])

  const logout = useCallback(async () => {
    // Revoke the refresh token server-side (best effort), then clear locally.
    try {
      await authApi.logout(tokenStore.getRefresh())
    } catch {
      // Token may already be expired/rotated; local logout still proceeds.
    }
    tokenStore.clear()
    clearCache()
    setUser(null)
  }, [])

  const refreshUser = useCallback(async () => {
    const { data } = await authApi.me()
    setUser(data)
    tokenStore.setUser(data)
    return data
  }, [])

  const updateUser = useCallback((patch) => {
    setUser((current) => {
      const next = { ...(current || {}), ...patch }
      tokenStore.setUser(next)
      return next
    })
  }, [])

  const hasRole = useCallback(
    (...roles) => Boolean(user && roles.includes(user.role)),
    [user],
  )

  const isAdmin = user?.role === 'ADMIN'
  const isHR = user?.role === 'HR'
  const canManage = isAdmin || isHR
  const isManager = user?.role === 'MANAGER'

  const value = useMemo(
    () => ({
      user,
      loading,
      login,
      logout,
      refreshUser,
      updateUser,
      hasRole,
      isAdmin,
      isHR,
      isManager,
      canManage,
    }),
    [user, loading, login, logout, refreshUser, updateUser, hasRole, isAdmin, isHR, isManager, canManage],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within an AuthProvider')
  return context
}
