import { beforeEach, describe, expect, it, vi } from 'vitest'
import { safeFilename, serverUrl } from './platform'
import { prepareUpload } from './upload'

describe('uploads', () => {
  it('gives files the type the server expects', () => {
    const { file, kind } = prepareUpload(new File(['x'], 'Solo.M4A', { type: 'audio/x-m4a' }))
    expect([file.type, file.name, kind]).toEqual(['audio/mp4', 'Solo.M4A', 'audio'])
  })
  it('refuses other files', () => {
    expect(() => prepareUpload(new File(['x'], 'notes.docx'))).toThrow(/file type/)
    expect(() => prepareUpload(new File([], 'page.png'))).toThrow(/empty/)
  })
})

it('makes safe file names', () => {
  expect(safeFilename('Für Elise / ../x', 'pdf')).toBe('Für Elise  x.pdf')
  expect(safeFilename('///', 'pdf')).toBe('Score.pdf')
})

it('keeps full addresses and completes server paths', () => {
  expect(serverUrl('https://files.example.com/a?b=c')).toBe('https://files.example.com/a?b=c')
  expect(serverUrl('/api/v1/jobs')).toBe(`${window.location.origin}/api/v1/jobs`)
})

describe('sessions', () => {
  const reply = (status: number, body: unknown) => new Response(JSON.stringify(body), { status })
  beforeEach(() => {
    vi.resetModules()
    // Node has an unfinished localStorage of its own, which hides the one from jsdom.
    const kept = new Map<string, string>()
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => kept.get(key) ?? null,
      setItem: (key: string, value: string) => kept.set(key, value),
      removeItem: (key: string) => kept.delete(key),
    })
  })

  it('refreshes once for several refused requests, without sending the old token', async () => {
    let good = 'one'
    const calls: string[] = []
    vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
      const path = new URL(url).pathname
      const auth = (init.headers as Record<string, string>).Authorization
      calls.push(`${path} ${auth ?? 'none'}`)
      if (path.endsWith('/login')) return reply(200, { access_token: 'one', refresh_token: null })
      if (path.endsWith('/refresh')) {
        good = 'two'
        return reply(200, { access_token: 'two', refresh_token: null })
      }
      return auth === `Bearer ${good}` ? reply(200, { ok: true }) : reply(401, { detail: 'expired' })
    })
    const { api, signIn } = await import('./api')
    await signIn('a@example.com', 'x')
    good = 'expired'
    await Promise.all([api('/jobs'), api('/users/me')])
    expect(calls.filter((c) => c.includes('/refresh'))).toEqual(['/api/v1/auth/refresh none'])
  })

  it('shows the message from the server, and does not refresh after a wrong password', async () => {
    const fetch = vi.fn(async () => reply(401, { detail: 'Incorrect email or password' }))
    vi.stubGlobal('fetch', fetch)
    const { signIn } = await import('./api')
    await expect(signIn('a@example.com', 'x')).rejects.toThrow('Incorrect email or password')
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it('stays signed in when signing out did not reach the server', async () => {
    const user = { id: 7 }
    vi.stubGlobal('fetch', async (url: string) => {
      if (url.endsWith('/logout')) throw new TypeError('offline')
      return reply(200, url.endsWith('/login') ? { access_token: 'one' } : user)
    })
    const { useSession } = await import('./session')
    await useSession.getState().signIn('a@example.com', 'x')
    await expect(useSession.getState().signOut()).rejects.toThrow(/could not be reached/)
    expect(useSession.getState().status).toBe('in')
  })

  it('stays signed in when the server cannot be reached', async () => {
    localStorage.setItem('trumpet-signed-in', '7')
    vi.stubGlobal('fetch', async () => {
      throw new TypeError('offline')
    })
    const { useSession } = await import('./session')
    await useSession.getState().start()
    expect(useSession.getState().status).toBe('offline')
    expect(localStorage.getItem('trumpet-signed-in')).toBe('7')
  })
})
