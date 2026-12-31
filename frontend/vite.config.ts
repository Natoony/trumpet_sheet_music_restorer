/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// `npm run build:ios` uses the "ios" mode, which leaves out the service worker:
// inside the app it would go on serving old files after an update.
export default defineConfig(({ mode }) => ({
  plugins: [
    react(),
    VitePWA({
      disable: mode === 'ios',
      registerType: 'autoUpdate',
      injectRegister: null,
      includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
      manifest: {
        name: 'Sheet Music Restorer',
        short_name: 'Sheet Music',
        description: 'Clean parts for any instrument, from worn pages and recordings',
        theme_color: '#F6F3EC',
        background_color: '#F6F3EC',
        display: 'standalone',
        icons: [
          { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,mjs,css,html,png,svg,woff2}'],
        globIgnores: ['**/{html2canvas,purify,index.es}*'], // parts of jsPDF that are never used
        maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
        navigateFallbackDenylist: [/^\/api\//],
        // Kept once an instrument has been played, rather than sending all of them to everyone.
        runtimeCaching: [{ urlPattern: /\.flac$/, handler: 'CacheFirst', options: { cacheName: 'instrument-sounds' } }],
      },
    }),
  ],
  build: { target: 'es2022', outDir: mode === 'ios' ? 'dist-ios' : 'dist' },
  worker: { format: 'es' },
  server: {
    fs: { allow: ['..'] }, // instruments.json is shared with the server
    // API_URL lets the tests use a server on another port.
    proxy: { '/api': { target: process.env.API_URL ?? 'http://localhost:8000', ws: true } },
  },
  test: { environment: 'jsdom', include: ['src/**/*.test.{ts,tsx}'] },
}))
