// Axios instance: base URL from env, JWT added to every request, 401 -> logout.
import axios from 'axios'

export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const TOKEN_KEY = 'pb_token'

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
}

const api = axios.create({ baseURL: `${API_URL}/api`, timeout: 20000 })

api.interceptors.request.use((config) => {
  const token = tokenStore.get()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const isLogin = error.config?.url?.includes('/auth/login')
    if (error.response?.status === 401 && !isLogin && tokenStore.get()) {
      tokenStore.clear()
      window.dispatchEvent(new Event('pb:logout')) // AuthContext listens and resets the user
    }
    return Promise.reject(error)
  },
)

// Every backend error has the shape {detail, code}; fall back to a friendly message.
export function errorMessage(error, fallback = 'Something went wrong. Please try again.') {
  if (!error?.response) return 'Cannot reach the server. Is the backend running?'
  const detail = error.response.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

export default api
