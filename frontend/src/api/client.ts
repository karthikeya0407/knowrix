/**
 * The one way the app talks to the API (/api/v1, same origin).
 *
 * - The access token is kept in memory only, never in localStorage: page scripts injected by
 *   an attacker could read storage, and a reload is cheap because the session comes back
 *   through the HttpOnly refresh cookie.
 * - A 401 triggers one refresh (shared by every request waiting at that moment) and one retry.
 * - Every failure becomes an ApiError carrying the API's code, message and request ID.
 */

export const API = '/api/v1'

export type ErrorDetail = { location?: (string | number)[]; message?: string; type?: string }

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null
  readonly details: ErrorDetail[]

  constructor(
    status: number,
    code: string,
    message: string,
    requestId: string | null = null,
    details: ErrorDetail[] = [],
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
    this.details = details
  }
}

let accessToken: string | null = null
let refreshing: Promise<boolean> | null = null
let sessionExpired: (() => void) | null = null

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function hasAccessToken(): boolean {
  return accessToken !== null
}

/** Called when a refresh fails while signed in (the session ended elsewhere or expired). */
export function onSessionExpired(callback: (() => void) | null): void {
  sessionExpired = callback
}

type TokenResponse = { access_token: string; refresh_token: string | null; expires_in: number }

/** Get a new access token through the refresh cookie. One request at a time, shared. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    try {
      const response = await fetch(`${API}/auth/refresh`, {
        method: 'POST',
        credentials: 'same-origin',
      })
      if (!response.ok) {
        accessToken = null
        return false
      }
      const tokens = (await response.json()) as TokenResponse
      accessToken = tokens.access_token
      return true
    } catch {
      return false
    } finally {
      refreshing = null
    }
  })()
  return refreshing
}

export type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  /** Sent as JSON. */
  json?: unknown
  /** Sent as multipart form data (uploads). */
  form?: FormData
  signal?: AbortSignal
  /** false for sign-in and registration: no token, no refresh on 401. */
  auth?: boolean
}

async function send(path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (options.auth !== false && accessToken) headers.Authorization = `Bearer ${accessToken}`
  let body: BodyInit | undefined
  if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.json)
  } else if (options.form) {
    body = options.form
  }
  return fetch(`${API}${path}`, {
    method: options.method ?? (body ? 'POST' : 'GET'),
    headers,
    body,
    signal: options.signal,
    credentials: 'same-origin',
  })
}

async function toError(response: Response): Promise<ApiError> {
  return errorFrom(response.status, await response.text().catch(() => ''))
}

function errorFrom(status: number, text: string): ApiError {
  try {
    const payload = JSON.parse(text) as {
      error?: { code?: string; message?: string; request_id?: string | null; details?: ErrorDetail[] }
    }
    if (payload.error?.code && payload.error.message) {
      return new ApiError(
        status,
        payload.error.code,
        payload.error.message,
        payload.error.request_id ?? null,
        payload.error.details ?? [],
      )
    }
  } catch {
    // Not JSON: a proxy error page, for example.
  }
  return new ApiError(
    status,
    'unexpected_response',
    status >= 500
      ? 'The server could not complete the request. Try again in a moment.'
      : `The request failed (HTTP ${status}).`,
  )
}

/** Call the API and return its JSON (undefined for 204). Throws ApiError. */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  let response: Response
  try {
    response = await send(path, options)
    if (response.status === 401 && options.auth !== false) {
      if (await refreshSession()) {
        response = await send(path, options)
      } else {
        sessionExpired?.()
      }
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Knowrix cannot be reached. Check your connection.')
  }
  if (!response.ok) throw await toError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/**
 * Upload a form with progress (fetch cannot report upload progress). Same rules as request():
 * the token from memory, one refresh and retry after a 401, ApiError on failure.
 */
export async function upload<T>(
  path: string,
  form: FormData,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  const attempt = () =>
    new Promise<{ status: number; text: string }>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${API}${path}`)
      xhr.setRequestHeader('Accept', 'application/json')
      if (accessToken) xhr.setRequestHeader('Authorization', `Bearer ${accessToken}`)
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && event.total > 0) onProgress(event.loaded / event.total)
      }
      xhr.onload = () => resolve({ status: xhr.status, text: xhr.responseText })
      xhr.onerror = () =>
        reject(new ApiError(0, 'network_error', 'Knowrix cannot be reached. Check your connection.'))
      xhr.onabort = () => reject(new DOMException('The upload was cancelled.', 'AbortError'))
      signal?.addEventListener('abort', () => xhr.abort(), { once: true })
      xhr.send(form)
    })
  let result = await attempt()
  if (result.status === 401) {
    if (await refreshSession()) {
      onProgress(0)
      result = await attempt()
    } else {
      sessionExpired?.()
    }
  }
  if (result.status < 200 || result.status >= 300) throw errorFrom(result.status, result.text)
  return JSON.parse(result.text) as T
}

export type StreamEvent = { event: string; data: unknown }

/**
 * POST JSON and read the Server-Sent Events of the response as they arrive (fetch + a reader:
 * EventSource cannot send a body or an Authorization header). An error before the stream
 * starts is a normal JSON error and becomes an ApiError; a 401 refreshes once and retries.
 */
export async function streamEvents(
  path: string,
  json: unknown,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const open = () => {
    const headers: Record<string, string> = {
      Accept: 'text/event-stream',
      'Content-Type': 'application/json',
    }
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`
    return fetch(`${API}${path}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(json),
      signal,
      credentials: 'same-origin',
    })
  }
  let response: Response
  try {
    response = await open()
    if (response.status === 401) {
      if (await refreshSession()) response = await open()
      else sessionExpired?.()
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Knowrix cannot be reached. Check your connection.')
  }
  if (!response.ok) throw await toError(response)
  if (!response.body) throw new ApiError(0, 'unexpected_response', 'The answer could not be read.')

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value.replace(/\r\n/g, '\n')
    let boundary: number
    while ((boundary = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      const parsed = parseEvent(block)
      if (parsed) onEvent(parsed)
    }
  }
}

export function parseEvent(block: string): StreamEvent | null {
  let event = 'message'
  const data: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data.push(line.slice(5).replace(/^ /, ''))
  }
  if (data.length === 0) return null
  try {
    return { event, data: JSON.parse(data.join('\n')) }
  } catch {
    return { event, data: data.join('\n') }
  }
}
