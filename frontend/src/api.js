import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000/api',
})

api.interceptors.request.use((config) => {
  try {
    config.headers['Accept-Language'] = localStorage.getItem('lang') || 'ru'
  } catch {
    config.headers['Accept-Language'] = 'ru'
  }
  return config
})

export function getErrorText(error) {
  if (!error.response) {
    return 'Cannot connect to the server.'
  }
  const data = error.response.data
  if (data.detail) {
    return Array.isArray(data.detail) ? data.detail[0] : data.detail
  }
  const first = Object.values(data)[0]
  if (Array.isArray(first)) {
    return first[0]
  }
  if (typeof first === 'object') {
    return Object.values(first)[0]
  }
  return 'Something went wrong.'
}

export function mediaUrl(path) {
  if (!path) return ''
  const base = import.meta.env.VITE_API_URL ? new URL(import.meta.env.VITE_API_URL).origin : 'http://localhost:8000'
  return `${base}${path}`
}

export default api
