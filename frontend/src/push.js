import { ref, computed } from 'vue'
import api from './api'
import { isIOS, isStandalone } from './pwa'

// Push-уведомления на это устройство (телефон или компьютер).
// iPhone: работают только в установленном приложении (Safari → «На экран „Домой“»), iOS 16.4+.

const supported = typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
export const pushState = ref('loading') // loading | unsupported | ios-install | off | on | denied | server-off
export const pushBusy = ref(false)
export const pushError = ref('')

const b64ToBytes = (b64) => {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4)
  const raw = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from([...raw].map(c => c.charCodeAt(0)))
}

async function registration() {
  // service worker регистрирует vite-plugin-pwa; в режиме разработки его нет
  const reg = await navigator.serviceWorker.getRegistration()
  return reg || null
}

let serverKey = null
export async function refreshPushState() {
  if (!supported) {
    pushState.value = isIOS && !isStandalone.value ? 'ios-install' : 'unsupported'
    return
  }
  try {
    const { data } = await api.get('/push/')
    if (!data.enabled) { pushState.value = 'server-off'; return }
    serverKey = data.public_key
    if (Notification.permission === 'denied') { pushState.value = 'denied'; return }
    const reg = await registration()
    const sub = reg && await reg.pushManager.getSubscription()
    pushState.value = sub && Notification.permission === 'granted' ? 'on' : 'off'
  } catch { pushState.value = 'unsupported' }
}

export async function enablePush() {
  pushBusy.value = true; pushError.value = ''
  try {
    const permission = await Notification.requestPermission()  // только по нажатию пользователя
    if (permission !== 'granted') { pushState.value = permission === 'denied' ? 'denied' : 'off'; return }
    const reg = await registration()
    if (!reg) { pushError.value = 'Обновите страницу и попробуйте ещё раз.'; return }
    if (!serverKey) await refreshPushState()
    let sub = await reg.pushManager.getSubscription()
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(serverKey) })
    await api.post('/push/', sub.toJSON())
    pushState.value = 'on'
  } catch (e) {
    pushError.value = 'Не удалось включить уведомления на этом устройстве.'
  } finally { pushBusy.value = false }
}

export async function disablePush() {
  pushBusy.value = true
  try {
    const reg = supported && await registration()
    const sub = reg && await reg.pushManager.getSubscription()
    if (sub) {
      await api.delete('/push/', { data: { endpoint: sub.endpoint } }).catch(() => {})
      await sub.unsubscribe()
    }
    pushState.value = 'off'
  } finally { pushBusy.value = false }
}

export async function sendTestPush() {
  await api.post('/push/test/')
}

export const pushLabel = computed(() => ({
  loading: '',
  unsupported: 'Этот браузер не поддерживает уведомления',
  'ios-install': 'На iPhone уведомления работают в установленном приложении',
  off: 'Уведомления о задачах выключены',
  on: 'Уведомления о задачах включены на этом устройстве',
  denied: 'Уведомления запрещены в настройках браузера',
  'server-off': 'Уведомления на сервере не настроены',
}[pushState.value]))
