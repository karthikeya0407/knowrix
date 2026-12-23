import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Link, Navigate, Outlet } from 'react-router'
import type { RouteObject } from 'react-router'

import { ApiError } from './api/client'
import { SessionProvider } from './auth/session'
import { AppShell } from './routes/AppShell'
import { Ask } from './routes/Ask'
import { DocumentPage } from './routes/DocumentPage'
import { Documents } from './routes/Documents'
import { Register } from './routes/Register'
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
        <Outlet />
      </SessionProvider>
    </QueryClientProvider>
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
        { path: '/sign-in', element: <SignIn /> },
        { path: '/register', element: <Register /> },
        {
          element: <AppShell />,
          children: [
            { path: '/', element: <Navigate to="/ask" replace /> },
            { path: '/ask', element: <Ask /> },
            { path: '/ask/:conversationId', element: <Ask /> },
            { path: '/documents', element: <Documents /> },
            { path: '/documents/:documentId', element: <DocumentPage /> },
          ],
        },
        { path: '*', element: <NotFound /> },
      ],
    },
  ]
}
