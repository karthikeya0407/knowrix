import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'

import { useSession } from '../auth/session'
import { Button, ErrorNote, Field } from '../components/ui'
import { AuthLayout } from './SignIn'

const MIN_PASSWORD = 12

export function Register() {
  const { session, register } = useSession()
  const navigate = useNavigate()
  const [error, setError] = useState<unknown>(null)
  const [tooShort, setTooShort] = useState(false)
  const [busy, setBusy] = useState(false)

  if (session.status === 'signed-in') return <Navigate to="/documents" replace />

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const password = String(form.get('password'))
    if (password.length < MIN_PASSWORD) {
      setTooShort(true)
      return
    }
    setTooShort(false)
    setBusy(true)
    setError(null)
    try {
      await register(String(form.get('email')), password, String(form.get('name') ?? ''), String(form.get('invite') ?? ''))
      navigate('/documents', { replace: true })
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Create your account">
      <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
        <Field label="Name" name="name" autoComplete="name" hint="Optional" />
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          aria-invalid={tooShort || undefined}
          hint={
            <span className={tooShort ? 'font-bold text-pencil' : undefined}>
              At least {MIN_PASSWORD} characters. A few unrelated words work well.
            </span>
          }
        />
        <Field label="Invite code" name="invite" autoComplete="off" hint="Only if you were given one: some Knowrix servers are invite-only." />
        <ErrorNote error={error} />
        <Button type="submit" busy={busy}>
          {busy ? 'Creating account…' : 'Create account'}
        </Button>
      </form>
      <p className="text-graphite">
        Already have an account?{' '}
        <Link to="/sign-in" className="font-bold text-ink underline underline-offset-4">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
