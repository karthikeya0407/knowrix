import { useState } from 'react'
import type { ComponentType, ReactNode, SVGProps } from 'react'
import { Link, Navigate, NavLink, Outlet, useLocation } from 'react-router'

import { useSession } from '../auth/session'
import { AskIcon, ChartIcon, DocumentIcon, GaugeIcon, HomeIcon, SearchIcon } from '../components/icons'
import { Button, Wordmark } from '../components/ui'

type Section = { to: string; label: string; icon: ComponentType<SVGProps<SVGSVGElement>>; end?: boolean }

// A section appears here only once its frontend phase is built (docs/FRONTEND_ROADMAP.md).
const SECTIONS: Section[] = [
  { to: '/', label: 'Home', icon: HomeIcon, end: true },
  { to: '/ask', label: 'Ask', icon: AskIcon },
  { to: '/documents', label: 'Documents', icon: DocumentIcon },
  { to: '/search', label: 'Search', icon: SearchIcon },
]
// Shown to administrators only (the API refuses everyone else).
const ADMIN_SECTIONS: Section[] = [
  { to: '/evaluation', label: 'Evaluation', icon: ChartIcon },
  { to: '/operations', label: 'Operations', icon: GaugeIcon },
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

  const { user } = session
  const admin = user.role === 'administrator'
  const name = user.full_name || user.email

  return (
    <div className="flex min-h-svh flex-col md:flex-row">
      <header className="flex shrink-0 flex-wrap items-center gap-x-6 gap-y-3 border-b border-rule bg-sheet/55 backdrop-blur-md px-5 py-4 md:sticky md:top-0 md:h-svh md:w-60 md:flex-col md:flex-nowrap md:items-stretch md:gap-8 md:border-r md:border-b-0 md:py-6">
        <Wordmark withMark />
        <nav aria-label="Sections" className="order-last -mx-5 w-[calc(100%+2.5rem)] flex gap-1 overflow-x-auto px-5 md:order-none md:mx-0 md:w-auto md:flex-col md:gap-6 md:overflow-visible md:px-0">
          <NavGroup sections={SECTIONS} />
          {admin && (
            <div className="contents md:block">
              <p className="mb-1 hidden px-3 text-sm text-graphite md:block" aria-hidden="true">
                Administration
              </p>
              <NavGroup sections={ADMIN_SECTIONS} />
            </div>
          )}
        </nav>
        <div className="ml-auto flex items-center gap-3 md:mt-auto md:ml-0 md:border-t md:border-rule md:pt-4">
          <span
            aria-hidden="true"
            className="grid size-9 shrink-0 place-items-center rounded-full bg-ink text-sm font-bold text-paper"
          >
            {initials(name)}
          </span>
          <div className="min-w-0">
            <Link
              to="/account"
              className="hidden truncate text-sm font-bold underline-offset-4 hover:underline md:block"
              title={`${user.email}: your account`}
            >
              {name}
            </Link>
            <Link to="/account" className="text-sm underline underline-offset-4 md:hidden">
              Account
            </Link>
            <Button
              variant="quiet"
              className="text-sm"
              busy={leaving}
              onClick={async () => {
                setLeaving(true)
                await signOut()
              }}
            >
              Sign out
            </Button>
          </div>
        </div>
      </header>
      <main className="min-w-0 flex-1 px-5 py-8 md:px-12 md:py-10">
        {/* Keyed by page, so each new page plays its entrance. A conversation's own address
            changes while its answer streams (/ask becomes /ask/<id>), so every /ask address
            counts as one page: re-mounting it would stop the answer. */}
        <div key={pageKey(location.pathname)} className="page-enter max-w-6xl">
          {children ?? <Outlet />}
        </div>
      </main>
    </div>
  )
}

function NavGroup({ sections }: { sections: Section[] }) {
  return (
    <ul className="flex gap-1 md:flex-col">
      {sections.map(({ to, label, icon: SectionIcon, end }) => (
        <li key={to}>
          <NavLink
            to={to}
            end={end}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-control px-3 py-2 transition-colors ${
                isActive
                  ? 'bg-sheet font-bold text-ink shadow-[inset_3px_0_0_var(--color-ink),0_0_0_1px_var(--color-rule)]'
                  : 'text-graphite hover:bg-sheet hover:text-ink'
              }`
            }
          >
            <SectionIcon className="shrink-0" />
            <span className="whitespace-nowrap">{label}</span>
          </NavLink>
        </li>
      ))}
    </ul>
  )
}

function pageKey(pathname: string): string {
  return pathname.startsWith('/ask') ? '/ask' : pathname
}

function initials(name: string): string {
  const parts = name.replace(/@.*/, '').split(/[\s._-]+/).filter(Boolean)
  const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] ?? '?').slice(0, 2)
  return letters.toUpperCase()
}
