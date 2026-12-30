import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Link, Outlet } from 'react-router'
import type { RouteObject } from 'react-router'

import { ApiError } from './api/client'
import { SessionProvider, useSession } from './auth/session'
import { Backdrop } from './components/Backdrop'
import { Account } from './routes/Account'
import { AppShell } from './routes/AppShell'
import { ComparePage } from './routes/ComparePage'
import { Ask } from './routes/Ask'
import { DocumentPage } from './routes/DocumentPage'
import { Evaluation } from './routes/Evaluation'
import { Home } from './routes/Home'
import { Landing } from './routes/Landing'
import { Operations } from './routes/Operations'
import { Documents } from './routes/Documents'
import { Register } from './routes/Register'
import { RunPage } from './routes/RunPage'
import { Search } from './routes/Search'
import { SignIn } from './routes/SignIn'

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // Client errors (4xx) will not fix themselves; retry only network and server errors.
        retry: (count, error) =>
          count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
        refetchOnWindowFocus: false,
      },
    },
  })
}

function Root({ client }: { client: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <SessionProvider>
        <Backdrop />
        <Outlet />
      </SessionProvider>
    </QueryClientProvider>
  )
}

/** "/" is the public home page for visitors and the signed-in home page for members. */
function HomeRoute() {
  const { session } = useSession()
  if (session.status === 'loading') {
    return (
      <p className="p-10 text-graphite" role="status">
        Opening Knowrix…
      </p>
    )
  }
  if (session.status === 'signed-out') return <Landing />
  return (
    <AppShell>
      <Home />
    </AppShell>
  )
}

function NotFound() {
  return (
    <main className="flex flex-col gap-3 p-10">
      <h1 className="text-2xl font-bold">There is no page here</h1>
      <p className="text-graphite">The address may be mistyped, or the page has moved.</p>
      <Link to="/documents" className="font-bold underline underline-offset-4">
        Go to your documents
      </Link>
    </main>
  )
}

export function routes(client: QueryClient): RouteObject[] {
  return [
    {
      element: <Root client={client} />,
      children: [
        { path: '/', element: <HomeRoute /> },
        { path: '/sign-in', element: <SignIn /> },
        { path: '/register', element: <Register /> },
        {
          element: <AppShell />,
          children: [
            // One route with an optional part: moving from /ask to the new conversation's address
            // keeps the page (and the answer being written) instead of building it anew.
            { path: '/ask/:conversationId?', element: <Ask /> },
            { path: '/documents', element: <Documents /> },
            { path: '/documents/:documentId', element: <DocumentPage /> },
            { path: '/search', element: <Search /> },
            { path: '/evaluation', element: <Evaluation /> },
            { path: '/evaluation/runs/:runId', element: <RunPage /> },
            { path: '/evaluation/compare', element: <ComparePage /> },
            { path: '/operations', element: <Operations /> },
            { path: '/account', element: <Account /> },
          ],
        },
        { path: '*', element: <NotFound /> },
      ],
    },
  ]
}
