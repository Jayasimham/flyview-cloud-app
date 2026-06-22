import axios from 'axios'
import { API_PREFIX, getApiUrl } from '../../env'

const getToken = (): string | null => {
  try {
    const raw = localStorage.getItem('token')
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export const api = axios.create({
  baseURL: `${getApiUrl()}${API_PREFIX}`,
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401) {
      window.location.href = '/login'
    }
    return Promise.reject(error)
  },
)

// Re-sync Authorization header when host refreshes the token
window.addEventListener('tokenRefreshed', (e) => {
  const token = (e as CustomEvent<{ accessToken: string }>).detail.accessToken
  if (token) api.defaults.headers.common.Authorization = `Bearer ${token}`
})
