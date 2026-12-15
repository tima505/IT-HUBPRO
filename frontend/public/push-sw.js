/* Push-уведомления IT HubPro: подключается к service worker приложения (workbox.importScripts). */
self.addEventListener('push', (event) => {
  let data = {}
  try { data = event.data ? event.data.json() : {} } catch { data = { body: event.data && event.data.text() } }
  const title = data.title || 'IT HubPro'
  event.waitUntil(self.registration.showNotification(title, {
    body: data.body || '',
    icon: '/pwa-192x192.png',
    badge: '/favicon-64.png',
    tag: data.tag || undefined,
    data: { url: data.url || '/#/tasks' },
    lang: 'ru',
  }))
})

// нажали на уведомление — открываем приложение (уже открытое окно, если есть) на нужной странице
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = new URL(event.notification.data?.url || '/#/tasks', self.location.origin).href
  event.waitUntil((async () => {
    const wins = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    for (const w of wins) {
      if (new URL(w.url).origin === self.location.origin) {
        await w.focus()
        if ('navigate' in w) await w.navigate(url)
        return
      }
    }
    await self.clients.openWindow(url)
  })())
})
