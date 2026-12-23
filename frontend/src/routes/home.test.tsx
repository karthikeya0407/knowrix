import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { setAccessToken } from '../api/client'
import { createQueryClient, routes } from '../app'
import { findLoosely } from '../ask/Answer'
import { apiError, fakeApi, tokens, user } from '../test/fakeApi'

const signedIn = {
  'POST /auth/refresh': () => tokens(),
  'GET /auth/me': () => ({ status: 200, json: user }),
}
const doc = (id: string, title: string, status: string) => ({ id, title, status, original_filename: `${id}.md`, created_at: '2026-12-20T10:00:00Z' })

function open(path: string) {
  const router = createMemoryRouter(routes(createQueryClient()), { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => setAccessToken(null))

describe('the public home page', () => {
  it('explains Knowrix to visitors and offers sign-up and sign-in', async () => {
    fakeApi({ 'POST /auth/refresh': () => apiError(401, 'authentication_failed', 'Missing refresh token.') })
    open('/')
    expect(await screen.findByRole('heading', { name: 'Answers you can check.', level: 1 })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: 'Create an account' })[0]).toHaveAttribute('href', '/register')
    expect(screen.getAllByRole('link', { name: 'Sign in' })[0]).toHaveAttribute('href', '/sign-in')
    expect(screen.getByRole('figure', { name: /example of an answer/i })).toBeInTheDocument()
    const steps = within(screen.getByRole('region', { name: 'How it works' })).getAllByRole('listitem')
    expect(steps.map((s) => within(s).getByRole('heading').textContent)).toEqual(['Upload', 'Ask', 'Check'])
    expect(screen.getByText('Not found in your documents')).toBeInTheDocument()
    expect(screen.getByText(/only the passages it needs are sent to Claude/)).toBeInTheDocument()
  })
})

describe('the signed-in home page', () => {
  it('signs in to the home page with recent conversations and document status', async () => {
    let signedInNow = false
    const api = fakeApi({
      'POST /auth/refresh': () => apiError(401, 'authentication_failed', 'Missing refresh token.'),
      'POST /auth/login': () => ((signedInNow = true), tokens()),
      'GET /auth/me': () => (signedInNow ? { status: 200, json: user } : apiError(401, 'authentication_failed', 'No.')),
      'GET /chat/conversations?limit=50&offset=0': () => ({
        status: 200,
        json: { items: [{ id: 'c1', title: 'Who approves travel?', created_at: '', updated_at: '2026-12-22T10:00:00Z' }], total: 1, limit: 50, offset: 0 },
      }),
      'GET /documents?limit=100&offset=0': () => ({
        status: 200,
        json: { items: [doc('d1', 'Travel policy', 'ready'), doc('d2', 'Leave policy', 'processing'), doc('d3', 'Scan', 'failed')], total: 3, limit: 100, offset: 0 },
      }),
    })
    const router = open('/sign-in')
    await userEvent.type(await screen.findByLabelText('Email'), 'ada@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery staple')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'What would you like to know, Ada?' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/')
    // The refresh token must go into the HttpOnly cookie, never to page scripts.
    expect(api.calls.find((c) => c.path === '/auth/login')?.body).toMatchObject({ email: 'ada@example.com', session: 'cookie' })
    expect(await screen.findByRole('link', { name: /Who approves travel\?/ })).toHaveAttribute('href', '/ask/c1')
    const library = screen.getByRole('region', { name: 'Your documents' })
    expect(await within(library).findByText(/ready for questions/)).toHaveTextContent('1 document is ready for questions; 1 is still being read.')
    expect(within(library).getByRole('link', { name: 'Scan' })).toHaveAttribute('href', '/documents/d3')
    expect(screen.getByRole('link', { name: 'Home' })).toHaveClass('font-bold')
  })

  it('hands a question over to Ask, which asks it once', async () => {
    const api = fakeApi({
      ...signedIn,
      'GET /chat/conversations?limit=50&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 50, offset: 0 } }),
      'GET /documents?limit=100&offset=0': () => ({ status: 200, json: { items: [doc('d1', 'Travel policy', 'ready')], total: 1, limit: 100, offset: 0 } }),
      'GET /documents?limit=1&offset=0': () => ({ status: 200, json: { items: [], total: 1, limit: 1, offset: 0 } }),
      'POST /chat': () => ({ status: 200, events: [['sources', { conversation_id: 'c9', sources: [] }], ['delta', { text: 'Five nights.' }]] }),
      'GET /chat/conversations/c9/messages?limit=100&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 100, offset: 0 } }),
    })
    const router = open('/')
    await userEvent.type(await screen.findByLabelText('Your question'), 'How many hotel nights?{Enter}')
    await waitFor(() => expect(router.state.location.pathname).toBe('/ask/c9'))
    expect(await screen.findByText('Five nights.')).toBeInTheDocument()
    expect(api.calls.filter((c) => c.path === '/chat')).toHaveLength(1)
    expect(api.calls.find((c) => c.path === '/chat')?.body).toMatchObject({ question: 'How many hotel nights?' })
  })

  it('points a new member to uploading first', async () => {
    fakeApi({
      ...signedIn,
      'GET /chat/conversations?limit=50&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 50, offset: 0 } }),
      'GET /documents?limit=100&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 100, offset: 0 } }),
    })
    open('/')
    expect(await screen.findByRole('link', { name: 'Upload your first document' })).toHaveAttribute('href', '/documents')
    expect(screen.queryByLabelText('Your question')).not.toBeInTheDocument()
    expect(screen.getByText('Your questions and their answers will be kept here.')).toBeInTheDocument()
  })
})

describe('finding a quote inside its passage', () => {
  it('matches across different spaces and line breaks', () => {
    const passage = 'Intro. Hotels\n\nHotel rooms are booked (at most 5). Done'
    const [start, end] = findLoosely(passage, 'Hotels Hotel rooms are booked (at most 5).')!
    expect(passage.slice(start, end)).toBe('Hotels\n\nHotel rooms are booked (at most 5).')
    expect(findLoosely(passage, 'not in it')).toBeNull()
  })
})
