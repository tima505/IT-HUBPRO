import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    vue(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['apple-touch-icon.png', 'favicon-64.png', 'push-sw.js'],
      manifest: {
        id: '/',
        name: 'IT HubPro — задачи, проекты и финансы',
        short_name: 'IT HubPro',
        description: 'Канбан-задачи, проекты, финансы и аналитика IT-компании',
        lang: 'ru',
        // установленное приложение открывается сразу в кабинете; главная `/` — сайт для клиентов
        start_url: '/#/cabinet',
        scope: '/',
        display: 'standalone',
        orientation: 'portrait',
        background_color: '#070a13',
        theme_color: '#070a13',
        categories: ['business', 'productivity'],
        icons: [
          { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
          { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
          { src: 'maskable-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
        shortcuts: [
          { name: 'Задачи', url: '/#/tasks', icons: [{ src: 'pwa-192x192.png', sizes: '192x192' }] },
          { name: 'Аналитика', url: '/#/analytics', icons: [{ src: 'pwa-192x192.png', sizes: '192x192' }] },
        ],
      },
      workbox: {
        // оболочка приложения работает офлайн; данные API всегда берутся из сети
        globPatterns: ['**/*.{js,css,html,png,svg,woff2}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//, /^\/admin\//, /^\/static\//],
        cleanupOutdatedCaches: true,
        // push-уведомления: обработчики push и нажатия на уведомление
        importScripts: ['push-sw.js'],
        runtimeCaching: [
          {
            urlPattern: /^https:\/\/fonts\.(googleapis|gstatic)\.com\/.*/i,
            handler: 'CacheFirst',
            options: {
              cacheName: 'google-fonts',
              expiration: { maxEntries: 20, maxAgeSeconds: 60 * 60 * 24 * 365 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
        ],
      },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      // бэкенд по умолчанию на :8000; другой порт — API_TARGET=http://127.0.0.1:8001 npm run dev
      '/api': process.env.API_TARGET || 'http://127.0.0.1:8000',
    },
  },
})
