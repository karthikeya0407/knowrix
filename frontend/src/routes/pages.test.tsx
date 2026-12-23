import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { setAccessToken } from '../api/client'
import { createQueryClient, routes } from '../app'
import { apiError, fakeApi, tokens, user } from '../test/fakeApi'

function open(path: string) {
  const router = createMemoryRouter(routes(createQueryClient()), { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

const signedOut = { 'POST /auth/refresh': () => apiError(401, 'authentication_failed', 'Missing refresh token.') }
const signedIn = {
  'POST /auth/refresh': () => tokens(),
  'GET /auth/me': () => ({ status: 200, json: user }),
}
const document = {
  id: 'd1',
  owner_id: user.id,
  title: 'Employee handbook',
  original_filename: 'handbook.pdf',
  content_type: 'application/pdf',
  status: 'ready',
  created_at: '2026-12-20T10:00:00Z',
  updated_at: '2026-12-20T10:01:00Z',
}

beforeEach(() => setAccessToken(null))

describe('signing in', () => {
  it('sends signed-out visitors to the sign-in page, which shows an example answer', async () => {
    fakeApi(signedOut)
    const router = open('/documents')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/sign-in')
    expect(screen.getByRole('figure', { name: /example of an answer/i })).toBeInTheDocument()
  })

  it('signs in with a cookie session and opens the documents', async () => {
    let signedInNow = false
    const api = fakeApi({
      'POST /auth/refresh': () => apiError(401, 'authentication_failed', 'Missing refresh token.'),
      'POST /auth/login': () => {
        signedInNow = true
        return tokens()
      },
      'GET /auth/me': () => (signedInNow ? { status: 200, json: user } : apiError(401, 'authentication_failed', 'No.')),
      'GET /documents?limit=50&offset=0': () => ({ status: 200, json: { items: [document], total: 1, limit: 50, offset: 0 } }),
    })
    open('/sign-in')
    await userEvent.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery staple')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Documents' })).toBeInTheDocument()
    const login = api.calls.find((c) => c.path === '/auth/login')
    expect(login?.body).toMatchObject({ email: 'ada@example.com', session: 'cookie' })
    expect(await screen.findByText('Employee handbook')).toBeInTheDocument()
  })

  it('shows the API message when sign-in fails', async () => {
    fakeApi({
      ...signedOut,
      'POST /auth/login': () => apiError(401, 'authentication_failed', 'Incorrect email or password.'),
    })
    open('/sign-in')
    await userEvent.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password.')
    expect(screen.getByRole('alert')).toHaveTextContent('Request ID req-123')
  })
})

describe('registering', () => {
  it('asks for a longer password before sending anything', async () => {
    const api = fakeApi(signedOut)
    open('/register')
    await userEvent.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'short')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(screen.getByLabelText('Password')).toHaveAttribute('aria-invalid', 'true')
    expect(api.calls.some((c) => c.path === '/auth/register')).toBe(false)
  })
})

describe('the documents page', () => {
  it('invites the first upload when there are no documents', async () => {
    fakeApi({ ...signedIn, 'GET /documents?limit=50&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 50, offset: 0 } }) })
    open('/documents')
    expect(await screen.findByText('Upload your first document')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Upload document' })).toBeInTheDocument()
  })

  it('lists documents with a status in words, not only colour', async () => {
    fakeApi({
      ...signedIn,
      'GET /documents?limit=50&offset=0': () => ({
        status: 200,
        json: { items: [document, { ...document, id: 'd2', title: 'Scan', status: 'failed' }], total: 2, limit: 50, offset: 0 },
      }),
    })
    open('/documents')
    expect(await screen.findByText('Ready')).toBeInTheDocument()
    expect(screen.getByText('Could not be read')).toBeInTheDocument()
    expect(screen.getByText('2 documents Knowrix can answer from')).toBeInTheDocument()
  })

  it('uploads a chosen file and says it is being read', async () => {
    const api = fakeApi({
      ...signedIn,
      'GET /documents?limit=50&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 50, offset: 0 } }),
      'POST /documents/upload': () => ({ status: 201, json: { ...document, status: 'uploaded', versions: [] } }),
    })
    open('/documents')
    await screen.findByText('Upload your first document')
    const file = new File(['# Handbook'], 'handbook.md', { type: 'text/markdown' })
    await userEvent.upload(screen.getByLabelText('Choose a document to upload'), file)
    expect(await screen.findByRole('status')).toHaveTextContent('Uploaded handbook.pdf.')
    expect(api.calls.find((c) => c.path === '/documents/upload')?.body).toBeInstanceOf(FormData)
  })

  it('signs out and returns to the sign-in page', async () => {
    const api = fakeApi({
      ...signedIn,
      'GET /documents?limit=50&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 50, offset: 0 } }),
      'POST /auth/logout': () => ({ status: 204 }),
    })
    open('/documents')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument())
    expect(api.calls.some((c) => c.path === '/auth/logout')).toBe(true)
  })
})
