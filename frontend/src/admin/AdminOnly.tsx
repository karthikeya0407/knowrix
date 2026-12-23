import type { ReactNode } from 'react'

import { useSession } from '../auth/session'

/** Administrator pages. The API refuses everyone else anyway (403); this only explains it. */
export function AdminOnly({ children }: { children: ReactNode }) {
  const { session } = useSession()
  if (session.status === 'signed-in' && session.user.role !== 'administrator') {
    return (
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">This page is for administrators</h1>
        <p className="max-w-[60ch] text-graphite">
          Ask an administrator of this Knowrix to give your account the administrator role if you
          need it.
        </p>
      </div>
    )
  }
  return <>{children}</>
}

export const isAdministrator = (role: string | undefined) => role === 'administrator'
