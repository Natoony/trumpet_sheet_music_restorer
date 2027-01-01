import { hasServer, isNative, nativeSession, serverUrl } from './platform'

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

export interface User {
  id: number
  email: string
  full_name: string | null
  created_at: string
  usage_today: number
  usage_limit: number
}

export type JobStatus = 'pending' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled'

export interface Job {
  id: string
  job_type: 'image' | 'audio'
  status: JobStatus
  title: string
  original_filename: string
  progress: number
  current_step: string | null
  page_count: number | null
  created_at: string
  error_message: string | null
}

export interface JobDetail extends Job {
  started_at: string | null
  options: { composer?: string | null }
  logs: string[]
}

export interface JobPage {
  items: Job[]
  total: number
  offset: number
}

interface Token {
  access_token: string
  refresh_token: string | null
}

interface Options {
  method?: string
  json?: unknown
  body?: FormData
  query?: Record<string, string | number | undefined>
}

let accessToken: string | null = null

const PREFIX = '/api/v1'
const PLATFORM: Record<string, string> = isNative ? { 'X-Client-Platform': 'native' } : {}

async function send(path: string, init: RequestInit): Promise<Response> {
  if (!hasServer) throw new ApiError('This copy of the app was built without a server address.', 0)
  let response: Response
  try {
    response = await fetch(serverUrl(path), init)
  } catch {
    throw new ApiError('The server could not be reached. Check your connection and try again.', 0)
  }
  if (response.ok) return response
  const { detail } = await response.json().catch(() => ({ detail: null }))
  throw new ApiError(errorText(detail, response.status), response.status)
}

function errorText(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0]?.msg) return detail[0].msg
  if (status === 429) return 'That was a lot of requests. Wait a while and try again.'
  return 'Something went wrong on the server. Try again in a moment.'
}

const authHeader = (token: string): Record<string, string> => ({ Authorization: `Bearer ${token}` })

async function request(path: string, options: Options): Promise<Response> {
  const { method = 'GET', json, body, query = {} } = options
  const params = Object.entries(query).filter(([, value]) => value !== undefined && value !== '')
  const search = params.length ? `?${new URLSearchParams(params.map(([k, v]) => [k, String(v)]))}` : ''
  const attempt = () =>
    send(`${PREFIX}${path}${search}`, {
      method,
      body: json === undefined ? body : JSON.stringify(json),
      headers: {
        ...(json === undefined ? {} : { 'Content-Type': 'application/json' }),
        ...(accessToken ? authHeader(accessToken) : {}),
      },
    })
  try {
    return await attempt()
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || !accessToken) throw error
    await refreshSession()
    return attempt()
  }
}

export const api = async <T>(path: string, options: Options = {}): Promise<T> => (await request(path, options)).json()
export const fetchFile = async (path: string) => (await request(path, {})).blob()

async function keep(response: Response) {
  const token: Token = await response.json()
  accessToken = token.access_token
  if (isNative && token.refresh_token) await nativeSession.set(token.refresh_token)
}

export async function signIn(email: string, password: string) {
  await keep(
    await send(`${PREFIX}/auth/login`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...PLATFORM },
      body: JSON.stringify({ email, password }),
    }),
  )
}

async function refresh() {
  const stored = isNative ? await nativeSession.get() : null
  await keep(
    await send(`${PREFIX}/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      headers: { ...PLATFORM, ...(stored ? authHeader(stored) : {}) },
    }),
  )
}

let refreshing: Promise<void> | null = null

/** A refresh token works once, so callers share one request and browser tabs take turns. */
export function refreshSession(): Promise<void> {
  const run = async () => {
    if (navigator.locks) await navigator.locks.request('session-refresh', refresh)
    else await refresh()
  }
  refreshing ??= run().finally(() => {
    refreshing = null
  })
  return refreshing
}

export async function signOut() {
  const stored = isNative ? await nativeSession.get() : null
  await send(`${PREFIX}/auth/logout`, {
    method: 'POST',
    credentials: 'include',
    headers: { ...PLATFORM, ...(stored ? authHeader(stored) : {}) },
  })
  await forgetSession()
}

export async function forgetSession() {
  accessToken = null
  if (isNative) await nativeSession.clear()
}

/**
 * Follows a job over a WebSocket. `onUpdate` gets every change and `onClose` runs once,
 * when the job has finished or the connection dropped.
 */
export function watchJob(id: string, onUpdate: (update: Partial<JobDetail>) => void, onClose: () => void) {
  const socket = new WebSocket(serverUrl(`${PREFIX}/jobs/${id}/ws`).replace(/^http/, 'ws'))
  socket.onopen = () => socket.send(JSON.stringify({ token: accessToken }))
  socket.onmessage = (event) => onUpdate(JSON.parse(event.data))
  socket.onclose = onClose
  return () => {
    socket.onclose = null
    socket.close()
  }
}
