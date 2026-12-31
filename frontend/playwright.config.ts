import { defineConfig, devices } from '@playwright/test'

const API = 8100
const WEB = 4180

// PYTHON picks the interpreter that has backend/requirements.txt installed.
// BROWSER_CHANNEL=msedge or chrome uses an installed browser instead of Playwright's own.
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  workers: 3,
  reporter: 'list',
  expect: { timeout: 15_000 }, // hashing a password takes seconds on a busy computer
  use: { baseURL: `http://localhost:${WEB}`, channel: process.env.BROWSER_CHANNEL },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], channel: process.env.BROWSER_CHANNEL } },
    { name: 'phone', use: { ...devices['Pixel 7'], channel: process.env.BROWSER_CHANNEL } },
  ],
  webServer: [
    { command: `"${process.env.PYTHON ?? 'python'}" e2e/server.py ${API}`, url: `http://127.0.0.1:${API}/healthz` },
    {
      command: `npx vite preview --port ${WEB} --strictPort`,
      url: `http://localhost:${WEB}`,
      env: { API_URL: `http://127.0.0.1:${API}` },
    },
  ],
})
