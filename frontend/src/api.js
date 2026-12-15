import axios from 'axios'
import { ref } from 'vue'

// Всплывающая ошибка (показывается в App.vue)
export const toast = ref('')
let toastTimer = null
export function showError(message) {
  toast.value = message
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toast.value = '' }, 6000)
}

// Понятный текст ошибки из ответа API (бэкенд всегда кладёт его в `detail`)
export function errorMessage(e, fallback = 'Не удалось выполнить действие') {
  const data = e?.response?.data
  if (typeof data?.detail === 'string') return data.detail
  if (!e?.response) return 'Нет связи с сервером'
  return fallback
}

const api = axios.create({ baseURL: '/api' })

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// ---- продление входа: пропуск истёк — тихо берём новый по refresh-токену и повторяем запрос ----
let refreshing = null  // один запрос продления на всех, даже если упало сразу несколько запросов
export function refreshAccess() {
  const refresh = localStorage.getItem('refresh')
  if (!refresh) return Promise.reject(new Error('no refresh'))
  if (!refreshing) {
    refreshing = axios.post('/api/auth/refresh/', { refresh })
      .then(async ({ data }) => {
        localStorage.setItem('access', data.access)
        if (data.refresh) localStorage.setItem('refresh', data.refresh)  // срок входа продлевается
        const { useAuth } = await import('./stores/auth')
        try { useAuth().token = data.access } catch { /* стор ещё не создан */ }
        return data.access
      })
      .finally(() => { refreshing = null })
  }
  return refreshing
}

async function logoutToLogin() {
  const { useAuth } = await import('./stores/auth')
  try { useAuth().logout() } catch { localStorage.removeItem('access') }
  if (location.hash !== '#/login') location.hash = '#/login'
}

api.interceptors.response.use(
  (r) => r,
  async (error) => {
    const cfg = error.config || {}
    const isAuthCall = /auth\/(login|refresh)/.test(cfg.url || '')
    if (error.response?.status === 401 && !isAuthCall && !cfg._retried && localStorage.getItem('refresh')) {
      try {
        const access = await refreshAccess()
        cfg._retried = true
        cfg.headers = { ...cfg.headers, Authorization: `Bearer ${access}` }
        return api(cfg)
      } catch (e) {
        // refresh просрочен или отозван — только тогда просим войти заново; при обрыве сети не выкидываем
        if (e?.response) await logoutToLogin()
        return Promise.reject(error)
      }
    }
    if (error.response && error.response.status === 401 && !isAuthCall) {
      await logoutToLogin()
    } else if (!isAuthCall && !cfg.silentError && cfg.method !== 'get') {
      // ошибки изменяющих запросов показываем всегда, если страница не обрабатывает их сама
      showError(errorMessage(error))
    }
    return Promise.reject(error)
  }
)

// Форматирование денег в тенге: 1 250 000 ₸
export function money(value) {
  const n = Number(value || 0)
  return n.toLocaleString('ru-RU', { maximumFractionDigits: 0 }).replace(/,/g, ' ') + ' ₸'
}

export function formatDate(d) {
  if (!d) return '—'
  const [y, m, day] = d.split('-')
  return `${day}.${m}.${y}`
}

export default api
