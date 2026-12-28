import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'

import { useSession } from '../auth/session'
import { SpecimenAnswer } from '../components/SpecimenAnswer'
import { Button, ErrorNote, Field, Wordmark } from '../components/ui'

/** The frame of the sign-in and registration pages: the form beside an example answer. */
export function AuthLayout({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="page-enter grid min-h-svh lg:grid-cols-[minmax(22rem,30rem)_1fr]">
      <main className="flex flex-col gap-10 bg-sheet px-6 py-10 sm:px-12">
        <Wordmark />
        <div className="flex max-w-sm flex-col gap-6">
          <h1 className="text-2xl font-bold">{title}</h1>
          {children}
        </div>
      </main>
      <aside className="hidden items-center px-12 py-16 lg:flex xl:px-24">
        <div className="max-w-xl">
          <SpecimenAnswer />
        </div>
      </aside>
    </div>
  )
}

export function SignIn() {
  const { session, signIn } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const next = (location.state as { from?: string } | null)?.from ?? '/'

  if (session.status === 'signed-in') return <Navigate to={next} replace />

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError(null)
    try {
      await signIn(String(form.get('email')), String(form.get('password')))
      navigate(next, { replace: true })
    } catch (caught) {
      setError(caught)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Sign in">
      {session.status === 'signed-out' && session.expired && !error && (
        <p className="border-l-4 border-rule px-4 py-2 text-graphite">
          Your session ended. Sign in again to continue.
        </p>
      )}
      <form onSubmit={submit} className="flex flex-col gap-5" noValidate>
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        <ErrorNote error={error} />
        <Button type="submit" busy={busy}>
          {busy ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
      <p className="text-graphite">
        New to Knowrix?{' '}
        <Link to="/register" className="font-bold text-ink underline underline-offset-4">
          Create an account
        </Link>
      </p>
    </AuthLayout>
  )
}
