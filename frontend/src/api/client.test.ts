import { beforeEach, describe, expect, it } from 'vitest'

import { apiError, fakeApi, tokens, user } from '../test/fakeApi'
import { ApiError, hasAccessToken, onSessionExpired, refreshSession, request, setAccessToken } from './client'

beforeEach(() => {
  setAccessToken(null)
  onSessionExpired(null)
})

describe('request', () => {
  it('sends the access token from memory and parses JSON', async () => {
    const api = fakeApi({ 'GET /auth/me': () => ({ status: 200, json: user }) })
    setAccessToken('access-1')
    expect(await request('/auth/me')).toEqual(user)
    expect(api.calls[0].headers.get('Authorization')).toBe('Bearer access-1')
  })

  it('refreshes once through the cookie and retries after a 401', async () => {
    let first = true
    const api = fakeApi({
      'GET /auth/me': ({ headers }) => {
        if (first) {
          first = false
          return apiError(401, 'authentication_failed', 'Expired.')
        }
        expect(headers.get('Authorization')).toBe('Bearer access-2')
        return { status: 200, json: user }
      },
      'POST /auth/refresh': () => tokens('access-2'),
    })
    setAccessToken('access-1')
    expect(await request('/auth/me')).toEqual(user)
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual([
      'GET /auth/me',
      'POST /auth/refresh',
      'GET /auth/me',
    ])
    // The refresh carries no token in its body: the HttpOnly cookie is the credential.
    expect(api.calls[1].body).toBeUndefined()
  })

  it('shares one refresh between requests that fail together', async () => {
    const api = fakeApi({
      'POST /auth/refresh': async () => {
        await new Promise((resolve) => setTimeout(resolve, 10))
        return tokens('access-2')
      },
    })
    const results = await Promise.all([refreshSession(), refreshSession(), refreshSession()])
    expect(results).toEqual([true, true, true])
    expect(api.calls.filter((c) => c.path === '/auth/refresh')).toHaveLength(1)
    expect(hasAccessToken()).toBe(true)
  })

  it('reports an ended session when the refresh fails', async () => {
    fakeApi({
      'GET /documents': () => apiError(401, 'authentication_failed', 'Expired.'),
      'POST /auth/refresh': () => apiError(401, 'authentication_failed', 'Invalid.'),
    })
    let expired = false
    onSessionExpired(() => (expired = true))
    setAccessToken('old')
    await expect(request('/documents')).rejects.toMatchObject({ status: 401 })
    expect(expired).toBe(true)
    expect(hasAccessToken()).toBe(false)
  })

  it('turns the API error format into an ApiError with code, message and request ID', async () => {
    fakeApi({
      'POST /auth/register': () =>
        apiError(422, 'validation_error', 'The request is invalid.', [
          { location: ['body', 'password'], message: 'String should have at least 12 characters' },
        ]),
    })
    const error = (await request('/auth/register', { json: {}, auth: false }).catch((e) => e)) as ApiError
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      code: 'validation_error',
      message: 'The request is invalid.',
      requestId: 'req-123',
    })
    expect(error.details[0].message).toContain('12 characters')
  })

  it('does not refresh for sign-in requests', async () => {
    const api = fakeApi({
      'POST /auth/login': () => apiError(401, 'authentication_failed', 'Incorrect email or password.'),
    })
    await expect(request('/auth/login', { json: {}, auth: false })).rejects.toMatchObject({
      message: 'Incorrect email or password.',
    })
    expect(api.calls).toHaveLength(1)
  })

  it('explains a server error that is not in the API format', async () => {
    fakeApi({ 'GET /documents': () => ({ status: 502 }) })
    await expect(request('/documents')).rejects.toMatchObject({
      code: 'unexpected_response',
      message: 'The server could not complete the request. Try again in a moment.',
    })
  })
})
