export const getApiUrl = (): string =>
  import.meta.env.VITE_API_URL || 'http://localhost:3000'

export const API_PREFIX = '/api'
export const AUTH_API_PREFIX = '/auth-api'
