import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL || '/api'

export const storage = {
  access: 'hrms_access_token',
  refresh: 'hrms_refresh_token',
  user: 'hrms_user',
}

export const tokenStore = {
  getAccess: () => localStorage.getItem(storage.access),
  getRefresh: () => localStorage.getItem(storage.refresh),
  setTokens: ({ access, refresh }) => {
    if (access) localStorage.setItem(storage.access, access)
    if (refresh) localStorage.setItem(storage.refresh, refresh)
  },
  setUser: (user) => localStorage.setItem(storage.user, JSON.stringify(user)),
  getUser: () => {
    try {
      return JSON.parse(localStorage.getItem(storage.user) || 'null')
    } catch {
      return null
    }
  },
  clear: () => {
    localStorage.removeItem(storage.access)
    localStorage.removeItem(storage.refresh)
    localStorage.removeItem(storage.user)
  },
}

const api = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 30000,
})

api.interceptors.request.use((config) => {
  const token = tokenStore.getAccess()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  const tenantSlug = localStorage.getItem('hrms_tenant')
  if (tenantSlug) {
    config.headers['X-Tenant-Slug'] = tenantSlug
  }
  return config
})

let refreshPromise = null

const refreshAccessToken = async () => {
  const refresh = tokenStore.getRefresh()
  if (!refresh) throw new Error('No refresh token')
  const { data } = await axios.post(`${BASE_URL}/auth/refresh/`, { refresh })
  tokenStore.setTokens({ access: data.access, refresh: data.refresh })
  return data.access
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const status = error.response?.status

    if (status === 401 && original && !original._retry && tokenStore.getRefresh()) {
      original._retry = true
      try {
        refreshPromise = refreshPromise || refreshAccessToken()
        const access = await refreshPromise
        refreshPromise = null
        original.headers.Authorization = `Bearer ${access}`
        return api(original)
      } catch (refreshError) {
        refreshPromise = null
        tokenStore.clear()
        if (!window.location.pathname.startsWith('/login')) {
          window.location.href = '/login'
        }
        return Promise.reject(refreshError)
      }
    }

    return Promise.reject(error)
  },
)

export const errorMessage = (error, fallback = 'Something went wrong. Please try again.') => {
  const data = error?.response?.data
  if (!data) return error?.message || fallback
  if (typeof data === 'string') return data
  if (data.detail) return data.detail
  if (Array.isArray(data)) return data.join(' ')
  if (typeof data === 'object') {
    const [key, value] = Object.entries(data)[0] || []
    if (key) {
      const text = Array.isArray(value) ? value.join(' ') : String(value)
      return `${key.replaceAll('_', ' ')}: ${text}`
    }
  }
  return fallback
}

/** Normalises DRF paginated and plain list responses. */
export const asList = (data) => {
  if (Array.isArray(data)) return data
  if (data && Array.isArray(data.results)) return data.results
  return []
}

export default api
