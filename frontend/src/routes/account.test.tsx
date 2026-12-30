import { render, screen } from '@testing-library/react'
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

const signedIn = {
  'POST /auth/refresh': () => tokens(),
  'GET /auth/me': () => ({ status: 200, json: user }),
}

async function fill(current: string, next: string, repeat = next) {
  await userEvent.type(await screen.findByLabelText('Current password'), current)
  await userEvent.type(screen.getByLabelText('New password'), next)
  await userEvent.type(screen.getByLabelText('Repeat new password'), repeat)
  await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
}

beforeEach(() => setAccessToken(null))

describe('the account page', () => {
  it('is reached from the name in the rail', async () => {
    fakeApi(signedIn)
    const router = open('/documents')
    await userEvent.click((await screen.findAllByRole('link', { name: /Ada Lovelace|Account/ }))[0])
    expect(router.state.location.pathname).toBe('/account')
    expect(await screen.findByRole('heading', { name: 'Your account' })).toBeInTheDocument()
    expect(screen.getByText('Signed in as ada@example.com')).toBeInTheDocument()
  })

  it('changes the password and keeps this browser signed in', async () => {
    const api = fakeApi({ ...signedIn, 'POST /auth/password': () => tokens('access-2') })
    open('/account')
    await fill('old password here', 'a brand new passphrase')
    expect(await screen.findByRole('status')).toHaveTextContent('Password changed')
    const call = api.calls.find((c) => c.path === '/auth/password')
    expect(call?.body).toEqual({
      current_password: 'old password here',
      new_password: 'a brand new passphrase',
      session: 'cookie',
    })
    expect(screen.getByRole('heading', { name: 'Your account' })).toBeInTheDocument()
  })

  it('checks the new password before sending anything', async () => {
    const api = fakeApi(signedIn)
    open('/account')
    await fill('old password here', 'short')
    expect(await screen.findByRole('alert')).toHaveTextContent('at least 12 characters')
    await userEvent.clear(screen.getByLabelText('New password'))
    await userEvent.clear(screen.getByLabelText('Repeat new password'))
    await userEvent.type(screen.getByLabelText('New password'), 'a brand new passphrase')
    await userEvent.type(screen.getByLabelText('Repeat new password'), 'a different passphrase')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('not the same')
    expect(api.calls.some((c) => c.path === '/auth/password')).toBe(false)
  })

  it('shows the API message for a wrong current password', async () => {
    fakeApi({
      ...signedIn,
      'POST /auth/password': () => apiError(422, 'wrong_password', 'The current password is not right.'),
    })
    open('/account')
    await fill('not my password', 'a brand new passphrase')
    expect(await screen.findByRole('alert')).toHaveTextContent('The current password is not right.')
  })

  it('signs out everywhere and returns to the sign-in page', async () => {
    const api = fakeApi({ ...signedIn, 'POST /auth/logout-everywhere': () => ({ status: 204 }) })
    const router = open('/account')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out everywhere' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/sign-in')
    expect(api.calls.some((c) => c.path === '/auth/logout-everywhere')).toBe(true)
  })
})
