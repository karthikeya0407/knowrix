import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { onSessionExpired, refreshSession } from '../api/client'
import * as api from '../api/endpoints'
import type { User } from '../api/endpoints'

type Session =
  | { status: 'loading'; user: null }
  | { status: 'signed-out'; user: null; expired?: boolean }
  | { status: 'signed-in'; user: User }

type SessionApi = {
  session: Session
  signIn: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName: string, inviteCode?: string) => Promise<void>
  signOut: () => Promise<void>
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>
  signOutEverywhere: () => Promise<void>
}

const SessionContext = createContext<SessionApi | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>({ status: 'loading', user: null })
  const queries = useQueryClient()

  useEffect(() => {
    let cancelled = false
    // A reload keeps no token in memory: the HttpOnly cookie brings the session back.
    ;(async () => {
      try {
        if (await refreshSession()) {
          const user = await api.getMe()
          if (!cancelled) setSession({ status: 'signed-in', user })
          return
        }
      } catch {
        // fall through: signed out
      }
      if (!cancelled) setSession({ status: 'signed-out', user: null })
    })()
    onSessionExpired(() => {
      queries.clear()
      setSession({ status: 'signed-out', user: null, expired: true })
    })
    return () => {
      cancelled = true
      onSessionExpired(null)
    }
  }, [queries])

  const signIn = useCallback(async (email: string, password: string) => {
    await api.signIn(email, password)
    setSession({ status: 'signed-in', user: await api.getMe() })
  }, [])

  const register = useCallback(
    async (email: string, password: string, fullName: string, inviteCode = '') => {
      await api.register(email, password, fullName, inviteCode)
      await signIn(email, password)
    },
    [signIn],
  )

  const signOut = useCallback(async () => {
    try {
      await api.signOut()
    } catch {
      // The session ends in this browser either way (the token is dropped from memory).
    } finally {
      queries.clear()
      setSession({ status: 'signed-out', user: null })
    }
  }, [queries])

  const changePassword = useCallback(async (currentPassword: string, newPassword: string) => {
    await api.changePassword(currentPassword, newPassword)
  }, [])

  const signOutEverywhere = useCallback(async () => {
    await api.signOutEverywhere()
    queries.clear()
    setSession({ status: 'signed-out', user: null })
  }, [queries])

  const value = useMemo(
    () => ({ session, signIn, register, signOut, changePassword, signOutEverywhere }),
    [session, signIn, register, signOut, changePassword, signOutEverywhere],
  )
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession(): SessionApi {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession must be used inside SessionProvider')
  return value
}
