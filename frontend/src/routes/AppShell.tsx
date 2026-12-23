import { useState } from 'react'
import type { ReactNode } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router'

import { useSession } from '../auth/session'
import { Button, Wordmark } from '../components/ui'

// A section appears here only once its frontend phase is built (docs/FRONTEND_ROADMAP.md).
const SECTIONS = [
  { to: '/', label: 'Home', end: true },
  { to: '/ask', label: 'Ask' },
  { to: '/documents', label: 'Documents' },
  { to: '/search', label: 'Search' },
]
// Shown to administrators only (the API refuses everyone else).
const ADMIN_SECTIONS = [
  { to: '/evaluation', label: 'Evaluation' },
  { to: '/operations', label: 'Operations' },
]

/** Signed-in pages: the rail with sections and account, and the page beside it. */
export function AppShell({ children }: { children?: ReactNode }) {
  const { session, signOut } = useSession()
  const location = useLocation()
  const [leaving, setLeaving] = useState(false)

  if (session.status === 'loading') {
    return (
      <p className="p-10 text-graphite" role="status">
        Opening Knowrix…
      </p>
    )
  }
  if (session.status === 'signed-out') {
    return <Navigate to="/sign-in" replace state={{ from: location.pathname }} />
  }

  return (
    <div className="flex min-h-svh flex-col md:flex-row">
      <header className="flex shrink-0 flex-wrap items-center gap-x-8 gap-y-3 border-b border-rule px-6 py-4 md:w-56 md:flex-col md:flex-nowrap md:items-stretch md:gap-8 md:border-r md:border-b-0 md:py-6">
        <Wordmark />
        <nav aria-label="Sections">
          <ul className="flex gap-6 md:flex-col md:gap-1">
            {[...SECTIONS, ...(session.user.role === 'administrator' ? ADMIN_SECTIONS : [])].map((section) => (
              <li key={section.to}>
                <NavLink
                  to={section.to}
                  end={'end' in section}
                  className={({ isActive }) =>
                    `block py-1 ${isActive ? 'font-bold text-ink' : 'text-graphite hover:text-ink'}`
                  }
                >
                  {section.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="ml-auto flex items-center gap-4 md:mt-auto md:ml-0 md:flex-col md:items-start md:gap-1">
          <p className="truncate text-sm text-graphite" title={session.user.email}>
            {session.user.full_name || session.user.email}
          </p>
          <Button
            variant="quiet"
            className="self-start"
            busy={leaving}
            onClick={async () => {
              setLeaving(true)
              await signOut()
            }}
          >
            Sign out
          </Button>
        </div>
      </header>
      <main className="min-w-0 flex-1 px-6 py-8 md:px-12 md:py-10">
        <div className="max-w-6xl">
          {children ?? <Outlet />}
        </div>
      </main>
    </div>
  )
}
