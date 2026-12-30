import { useState } from 'react'
import type { FormEvent } from 'react'

import { ApiError } from '../api/client'
import { useSession } from '../auth/session'
import { Button, ErrorNote, Field } from '../components/ui'

const MIN_PASSWORD = 12

/** The signed-in person's account: change the password, or end every session. */
export function Account() {
  const { session, changePassword, signOutEverywhere } = useSession()
  const [error, setError] = useState<unknown>(null)
  const [changed, setChanged] = useState(false)
  const [busy, setBusy] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const [leaveError, setLeaveError] = useState<unknown>(null)

  if (session.status !== 'signed-in') return null
  const { user } = session

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const current = String(form.get('current'))
    const next = String(form.get('new'))
    setChanged(false)
    setError(null)
    if (next.length < MIN_PASSWORD) {
      setError(new ApiError(422, 'invalid_request', `Use at least ${MIN_PASSWORD} characters for the new password.`))
      return
    }
    if (next !== String(form.get('repeat'))) {
      setError(new ApiError(422, 'invalid_request', 'The two new passwords are not the same.'))
      return
    }
    setBusy(true)
    try {
      await changePassword(current, next)
      formElement.reset()
      setChanged(true)
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-labelledby="account-title" className="flex max-w-xl flex-col gap-10">
      <div className="flex flex-col gap-1">
        <h1 id="account-title" className="text-2xl font-bold">
          Your account
        </h1>
        <p className="text-graphite">Signed in as {user.email}</p>
      </div>

      <form onSubmit={submit} className="flex flex-col gap-5" noValidate aria-labelledby="password-title">
        <h2 id="password-title" className="text-lg font-bold">
          Change password
        </h2>
        <Field label="Current password" name="current" type="password" autoComplete="current-password" required />
        <Field
          label="New password"
          name="new"
          type="password"
          autoComplete="new-password"
          hint={`At least ${MIN_PASSWORD} characters. Every other device is signed out.`}
          required
        />
        <Field label="Repeat new password" name="repeat" type="password" autoComplete="new-password" required />
        <ErrorNote error={error} />
        {changed && (
          <p role="status" className="border-l-4 border-ink bg-sheet px-4 py-3">
            Password changed. Your other devices are signed out; this one stays signed in.
          </p>
        )}
        <div>
          <Button type="submit" busy={busy}>
            {busy ? 'Changing…' : 'Change password'}
          </Button>
        </div>
      </form>

      <div className="flex flex-col gap-3 border-t border-rule pt-8">
        <h2 className="text-lg font-bold">Sign out everywhere</h2>
        <p className="text-graphite">
          Ends your session on every device, this one included. Use it if you signed in on a
          computer you no longer use, or think someone else has your password.
        </p>
        <ErrorNote error={leaveError} />
        <div>
          <Button
            variant="danger"
            busy={leaving}
            onClick={async () => {
              setLeaving(true)
              setLeaveError(null)
              try {
                await signOutEverywhere()
              } catch (caught) {
                setLeaveError(caught)
                setLeaving(false)
              }
            }}
          >
            Sign out everywhere
          </Button>
        </div>
      </div>
    </section>
  )
}
