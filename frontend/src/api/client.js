import axios from 'axios'

// The access token lives only in memory (never localStorage) to limit XSS exposure.
// The refresh token is an httpOnly cookie the browser sends to /api/v1/auth/*.
let accessToken = null
let onAuthFailure = () => {}

export const setAccessToken = (token) => {
  accessToken = token
}
export const setAuthFailureHandler = (fn) => {
  onAuthFailure = fn
}

const api = axios.create({ baseURL: '/api/v1', withCredentials: true })

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`
  return config
})

// One refresh at a time: concurrent 401s wait for the same refresh call.
let refreshPromise = null
export function refreshSession() {
  if (!refreshPromise) {
    refreshPromise = axios
      .post('/api/v1/auth/refresh', null, { withCredentials: true })
      .then((res) => {
        setAccessToken(res.data.access_token)
        return res.data
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

api.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config
    const status = error.response?.status
    const isAuthCall = original?.url?.startsWith('/auth/')
    if (status === 401 && !original._retried && !isAuthCall) {
      original._retried = true
      try {
        await refreshSession()
        return api(original)
      } catch {
        setAccessToken(null)
        onAuthFailure()
      }
    }
    return Promise.reject(error)
  },
)

/** Turn an axios error into a human-readable message. */
export function errorMessage(err, fallback = 'Something went wrong. Please try again.') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) {
    // FastAPI/Pydantic validation errors
    return detail.map((d) => d.msg?.replace(/^Value error, /, '')).join(' ')
  }
  if (err?.response?.status === 429) return 'Too many attempts. Please wait a minute and try again.'
  return fallback
}

export default api
