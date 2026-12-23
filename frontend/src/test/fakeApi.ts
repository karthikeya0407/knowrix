import { vi } from 'vitest'

type Result = { status: number; json?: unknown; events?: [string, unknown][]; instant?: boolean }
type Handler = (request: { method: string; path: string; body: unknown; headers: Headers }) =>
  | Result
  | Promise<Result>

/** Replace fetch with handlers keyed by "METHOD /path" (the path after /api/v1). */
export function fakeApi(handlers: Record<string, Handler>) {
  const calls: { method: string; path: string; body: unknown; headers: Headers }[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = new URL(String(input), 'http://localhost')
    const path = url.pathname.replace(/^\/api\/v1/, '') + url.search
    const method = init.method ?? 'GET'
    const headers = new Headers(init.headers)
    const body = typeof init.body === 'string' ? JSON.parse(init.body) : init.body
    const call = { method, path, body, headers }
    calls.push(call)
    const handler = handlers[`${method} ${path}`] ?? handlers[`${method} ${url.pathname.replace(/^\/api\/v1/, '')}`]
    if (!handler) return new Response(null, { status: 404 })
    const result = await handler(call)
    if (result.events) {
      // Server-Sent Events, one event per chunk, as a stream.
      const encoder = new TextEncoder()
      const events = result.events
      const stream = new ReadableStream<Uint8Array>({
        async pull(controller) {
          const next = events.shift()
          if (!next) return controller.close()
          if (!result.instant) await new Promise((resolve) => setTimeout(resolve, 2))
          controller.enqueue(encoder.encode(`event: ${next[0]}\ndata: ${JSON.stringify(next[1])}\n\n`))
        },
      })
      return new Response(stream, { status: result.status, headers: { 'Content-Type': 'text/event-stream' } })
    }
    return new Response(result.json === undefined ? null : JSON.stringify(result.json), {
      status: result.status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fetchMock)
  return { calls, fetchMock }
}

export const user = {
  id: '01a2a036-c90e-74f5-80ee-36703774d2c6',
  email: 'ada@example.com',
  full_name: 'Ada Lovelace',
  role: 'user',
  is_active: true,
  created_at: '2026-12-23T08:00:00Z',
}

export const tokens = (access = 'access-1') => ({
  status: 200,
  json: { access_token: access, refresh_token: null, token_type: 'bearer', expires_in: 900 },
})

export const apiError = (status: number, code: string, message: string, details: unknown[] = []) => ({
  status,
  json: { error: { code, message, request_id: 'req-123', details } },
})

type XhrHandler = (request: { url: string; headers: Record<string, string>; body: unknown }) => { status: number; json?: unknown }

/** Replace XMLHttpRequest (used for uploads with progress) with handlers keyed by path. */
export function fakeUploads(handlers: Record<string, XhrHandler>) {
  const calls: { url: string; headers: Record<string, string>; body: unknown }[] = []
  class FakeXhr {
    status = 0
    responseText = ''
    url = ''
    headers: Record<string, string> = {}
    upload: { onprogress: ((event: { lengthComputable: boolean; loaded: number; total: number }) => void) | null } = { onprogress: null }
    onload: (() => void) | null = null
    onerror: (() => void) | null = null
    onabort: (() => void) | null = null
    open(_method: string, url: string) {
      this.url = url
    }
    setRequestHeader(name: string, value: string) {
      this.headers[name] = value
    }
    abort() {
      this.onabort?.()
    }
    send(body: unknown) {
      const path = this.url.replace(/^\/api\/v1/, '')
      calls.push({ url: path, headers: this.headers, body })
      setTimeout(() => {
        this.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 })
        setTimeout(() => {
          const handler = handlers[path]
          const result = handler ? handler({ url: path, headers: this.headers, body }) : { status: 404 }
          this.status = result.status
          this.responseText = result.json === undefined ? '' : JSON.stringify(result.json)
          this.onload?.()
        }, 5)
      }, 5)
    }
  }
  vi.stubGlobal('XMLHttpRequest', FakeXhr)
  return { calls }
}
