import { vi } from 'vitest'

type Handler = (request: { method: string; path: string; body: unknown; headers: Headers }) =>
  | { status: number; json?: unknown }
  | Promise<{ status: number; json?: unknown }>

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
