import { readFile } from 'node:fs/promises'
import { expect, test as base, type Page } from '@playwright/test'

/** Fails a test when the page logs an error, even if everything looks right. */
const test = base.extend({
  page: async ({ page }, use) => {
    const problems: string[] = []
    page.on('pageerror', (error) => problems.push(error.message))
    page.on('console', (message) => message.type() === 'error' && problems.push(message.text()))
    await use(page)
    expect(problems.filter((p) => !EXPECTED.test(p))).toEqual([])
  },
})
// A refused sign-in and a deleted score answer 4xx on purpose, and browsers log those.
const EXPECTED = /status of (400|401|404)/

const PASSWORD = 'Valve-Oil-1902'
let count = 0

async function signUp(page: Page) {
  const email = `player-${Date.now()}-${process.pid}-${count++}@example.com`
  await page.goto('/sign-up')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'No scores yet' })).toBeVisible()
  return email
}

const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAIAAAACUFjqAAAAEklEQVR4nGP8z4APMOGVHbHSAEEsAROxCnMTAAAAAElFTkSuQmCC',
  'base64',
)

async function chooseInstrument(page: Page, field: string, search: string, name: string) {
  await page.getByRole('combobox', { name: field }).fill(search)
  await page.getByRole('option', { name, exact: true }).click()
  await expect(page.getByRole('combobox', { name: field })).toHaveValue(name)
}

async function upload(page: Page, title: string) {
  await page.goto('/scan')
  await page.locator('input[type=file]').first().setInputFiles({ name: 'march.png', mimeType: 'image/png', buffer: PNG })
  await page.getByLabel('Title').fill(title)
  const writtenFor = page.getByRole('combobox', { name: 'Written for' })
  if (!(await writtenFor.inputValue())) {
    // Nothing is guessed: the page cannot be sent before the instrument is chosen.
    await page.getByRole('button', { name: 'Restore this page' }).click()
    await expect(page).toHaveURL(/scan$/)
    await chooseInstrument(page, 'Written for', 'Bb trump', 'B♭ trumpet')
  }
  await page.getByRole('button', { name: 'Restore this page' }).click()
  await expect(page).toHaveURL(/scores\//)
}

/** A B flat major scale at concert pitch, as a WAV file. */
function scale(): Buffer {
  const rate = 22050
  const pitches = [58, 60, 62, 63, 65, 67, 69, 70]
  const wav = Buffer.alloc(44 + pitches.length * rate)
  wav.write('RIFF')
  wav.writeUInt32LE(wav.length - 8, 4)
  wav.write('WAVEfmt ', 8)
  wav.writeUInt32LE(16, 16)
  wav.writeUInt16LE(1, 20)
  wav.writeUInt16LE(1, 22)
  wav.writeUInt32LE(rate, 24)
  wav.writeUInt32LE(rate * 2, 28)
  wav.writeUInt16LE(2, 32)
  wav.writeUInt16LE(16, 34)
  wav.write('data', 36)
  wav.writeUInt32LE(wav.length - 44, 40)
  for (let i = 0; i < (pitches.length * rate) / 2; i++) {
    const note = Math.floor(i / (rate / 2))
    const t = (i % (rate / 2)) / rate
    const loud = Math.min(t / 0.02, 1, Math.max(0.46 - t, 0) / 0.02)
    const phase = 2 * Math.PI * 440 * 2 ** ((pitches[note] - 69) / 12) * (i / rate)
    wav.writeInt16LE(Math.round(9000 * loud * (Math.sin(phase) + Math.sin(2 * phase) / 2)), 44 + i * 2)
  }
  return wav
}

test('sign up, scan, watch it work, save, find it again and delete it', async ({ page }) => {
  await signUp(page)
  await upload(page, 'Morning March')
  await expect(page.getByRole('progressbar')).toBeVisible()
  await expect(page.getByText('Reading the notes, page 1')).toBeVisible()
  await expect(page.getByRole('img', { name: 'Morning March, page 1 of 1' })).toBeVisible({ timeout: 15_000 })

  const [pdf] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Save PDF' }).click()])
  expect(pdf.suggestedFilename()).toBe('Morning March - Concert pitch.pdf')
  expect((await readFile(await pdf.path())).subarray(0, 5).toString()).toBe('%PDF-')
  await chooseInstrument(page, 'Show for', 'alto sax', 'Alto saxophone')
  await expect(page.getByRole('img', { name: 'Morning March, page 2 of 2' })).toBeVisible()
  const [xml] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Save MusicXML' }).click()])
  expect(xml.suggestedFilename()).toBe('Morning March - Alto saxophone.musicxml')

  expect((await readFile(await xml.path())).toString()).toContain('<chromatic>-9</chromatic>')
  await page.reload()
  await expect(page.getByRole('combobox', { name: 'Show for' })).toHaveValue('Alto saxophone')
  const saved = page.waitForResponse((response) => response.request().method() === 'PATCH')
  await page.getByLabel('Composer').fill('B. Writer')
  await page.getByLabel('Composer').press('Enter')
  await saved
  await page.reload()
  await expect(page.getByLabel('Composer')).toHaveValue('B. Writer')
  // Going straight from the field to Save PDF has to wait for the new name, or the file has the old one.
  let named = false
  await page.route('**/jobs/*', async (route) => {
    if (route.request().method() !== 'PATCH') return route.fallback()
    await new Promise((done) => setTimeout(done, 500))
    await route.continue()
  })
  page.on('response', (response) => { named ||= response.request().method() === 'PATCH' })
  await page.getByLabel('Composer').fill('C. Writer')
  const [renamed] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Save PDF' }).click()])
  expect(named).toBe(true)
  await renamed.path()
  await page.unroute('**/jobs/*')
  await chooseInstrument(page, 'Show for', 'tuba', 'Tuba')
  await chooseInstrument(page, 'Show for', 'bass flute', 'Bass flute')
  await expect(page.getByText(/outside the usual written range/)).toHaveCount(0)

  await page.goto('/')
  await page.getByRole('searchbox').fill('march')
  await page.getByRole('link', { name: /Morning March/ }).click()
  page.on('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Delete' }).click()
  await expect(page.getByRole('heading', { name: 'No scores yet' })).toBeVisible()
})

test('a finished scan plays with the sound of the chosen instrument', async ({ page }) => {
  await signUp(page)
  await upload(page, 'Evening Song')
  await expect(page.getByRole('button', { name: 'Play the score' })).toBeEnabled({ timeout: 20_000 })
  await chooseInstrument(page, 'Show for', 'alto sax', 'Alto saxophone')
  const [sound] = await Promise.all([
    page.waitForResponse(/\/66-.*\.flac$/), // General MIDI's alto saxophone
    page.getByRole('button', { name: 'Play the score' }).click(),
  ])
  expect(sound.ok()).toBe(true)
  await expect(page.getByText(/^Bar \d+$/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Play the score' })).toBeVisible() // it ends by itself
})

test('a session survives a reload and ends on sign out', async ({ page }) => {
  const email = await signUp(page)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'No scores yet' })).toBeVisible()
  await page.goto('/account')
  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.goto('/account')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()

  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('Wrong-Valve-1902')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Account', exact: true })).toBeVisible()
})

test('a page that cannot be read says why', async ({ page }) => {
  await signUp(page)
  await upload(page, 'Unreadable')
  await expect(page.getByRole('alert')).toHaveText('No staves were found on this page.', { timeout: 20_000 }) // scans run one at a time
  await expect(page.getByRole('link', { name: 'Try another file' })).toBeVisible()
})

test('a score or list that fails to load can be tried again', async ({ page }) => {
  await signUp(page)
  await upload(page, 'Second Try')
  await expect(page.getByRole('img', { name: 'Second Try, page 1 of 1' })).toBeVisible({ timeout: 20_000 })
  const score = page.url()
  for (const [url, failed, loaded] of [
    ['/', page.getByRole('heading', { name: 'Your scores' }), page.getByRole('link', { name: /Second Try/ })],
    [score, page.getByRole('heading', { name: 'This score could not be opened' }), page.getByRole('heading', { name: 'Second Try' })],
  ] as const) {
    // 400 rather than 500, because the app repeats a 500 by itself first.
    await page.route(/api\/v1\/jobs/, (route) => route.fulfill({ status: 400, json: { detail: 'Not now.' } }))
    await page.goto(url)
    await expect(failed).toBeVisible()
    await expect(page.getByRole('alert')).toHaveText('Not now.')
    await page.unroute(/api\/v1\/jobs/)
    await page.getByRole('button', { name: 'Try again' }).click()
    await expect(loaded).toBeVisible()
    await expect(page.getByRole('alert')).toHaveCount(0)
  }
})

test('a running scan can be cancelled, and progress works without a WebSocket', async ({ page }) => {
  await page.addInitScript(() => {
    // A proxy that does not pass WebSockets on looks like this.
    window.WebSocket = class extends EventTarget {
      onclose?: () => void
      close() {}
      constructor() {
        super()
        setTimeout(() => this.onclose?.(), 50)
      }
    } as unknown as typeof WebSocket
  })
  await signUp(page)
  await upload(page, 'Slow')
  await expect(page.getByText('Reading the notes, page 1')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByText(/^Running for 0:\d\d/)).toBeVisible()
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByText('You cancelled this one.')).toBeVisible()
})

test('transcribe a recording, correct it and save every format', async ({ page }) => {
  await page.goto('/transcribe')
  await page.locator('input[type=file]').setInputFiles({ name: 'my_scale.wav', mimeType: 'audio/wav', buffer: scale() })
  await expect(page.locator('.score [data-i]')).toHaveCount(8)
  await expect(page.getByLabel('Title')).toHaveValue('my scale')
  await expect(page.getByLabel('Tempo')).toHaveValue('120')

  await page.locator('.score [data-i="0"]').click()
  await expect(page.getByText('B♭3', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Key')).toHaveValue('-2')
  await chooseInstrument(page, 'Show for', 'Bb trump', 'B♭ trumpet')
  await expect(page.getByText('C4, no valves')).toBeVisible()
  await expect(page.getByLabel('Key').locator('option:checked')).toHaveText('C major')
  await page.getByRole('button', { name: 'Half a step higher' }).click()
  await expect(page.getByText('C♯4, valves 1-2-3')).toBeVisible()
  await page.getByRole('button', { name: 'Undo' }).click()
  await expect(page.getByText('C4, no valves')).toBeVisible()

  for (const [button, name, start] of [
    ['Save PDF', 'my scale - Bb trumpet.pdf', '%PDF-'],
    ['Save MusicXML', 'my scale - Bb trumpet.musicxml', '<?xml'],
    ['Save MIDI', 'my scale - Bb trumpet.mid', 'MThd'],
  ]) {
    const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: button }).click()])
    expect(file.suggestedFilename()).toBe(name)
    expect((await readFile(await file.path())).toString('latin1').startsWith(start)).toBe(true)
  }

  // Playing opens the note buttons. Stop has to stay where Play was, or a tap on it changes a note.
  const place = await page.getByRole('button', { name: 'Play the score' }).evaluate((button) => button.getBoundingClientRect().top + scrollY)
  await page.getByRole('button', { name: 'Play the score' }).click()
  await expect(page.locator('.score .selected[data-i="1"]')).toBeVisible()
  expect(await page.getByRole('button', { name: 'Stop' }).evaluate((button) => button.getBoundingClientRect().top + scrollY)).toBe(place)
  await page.getByRole('button', { name: 'Stop' }).click()
})

test('no page is wider than the screen', async ({ page }) => {
  await signUp(page)
  for (const path of ['/', '/scan', '/transcribe', '/account', '/nowhere']) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  }
})
