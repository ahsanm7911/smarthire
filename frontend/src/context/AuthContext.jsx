import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { refreshSession, setAccessToken, setAuthFailureHandler } from '../api/client'
import { authApi } from '../api/endpoints'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const applySession = useCallback((data) => {
    setAccessToken(data.access_token)
    setUser(data.user)
  }, [])

  const clearSession = useCallback(() => {
    setAccessToken(null)
    setUser(null)
  }, [])

  // On first load, try a silent refresh using the httpOnly cookie.
  useEffect(() => {
    setAuthFailureHandler(clearSession)
    refreshSession()
      .then(applySession)
      .catch(clearSession)
      .finally(() => setLoading(false))
  }, [applySession, clearSession])

  const value = useMemo(
    () => ({
      user,
      loading,
      setUser,
      login: async (creds) => applySession(await authApi.login(creds)),
      register: async (data) => applySession(await authApi.register(data)),
      logout: async () => {
        try {
          await authApi.logout()
        } finally {
          clearSession()
        }
      },
      clearSession,
    }),
    [user, loading, applySession, clearSession],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
