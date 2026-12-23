/** Typed calls to the API. Shapes come from the generated contract types (schema.ts). */

import { request, setAccessToken } from './client'
import type { components } from './schema'

export type User = components['schemas']['UserResponse']
export type Document = components['schemas']['DocumentResponse']
export type DocumentDetail = components['schemas']['DocumentDetailResponse']
export type DocumentList = components['schemas']['DocumentListResponse']
export type DocumentStatus = components['schemas']['DocumentStatus']
type Tokens = components['schemas']['TokenResponse']

export async function signIn(email: string, password: string): Promise<void> {
  // "cookie": the refresh token goes into an HttpOnly cookie and never reaches this code.
  const tokens = await request<Tokens>('/auth/login', {
    json: { email, password, session: 'cookie' },
    auth: false,
  })
  setAccessToken(tokens.access_token)
}

export async function register(email: string, password: string, fullName: string): Promise<void> {
  await request<User>('/auth/register', {
    json: { email, password, full_name: fullName.trim() || null },
    auth: false,
  })
}

export async function signOut(): Promise<void> {
  try {
    await request<void>('/auth/logout', { method: 'POST', auth: false })
  } finally {
    setAccessToken(null)
  }
}

export function getMe(): Promise<User> {
  return request<User>('/auth/me')
}

export function listDocuments(limit = 50, offset = 0): Promise<DocumentList> {
  return request<DocumentList>(`/documents?limit=${limit}&offset=${offset}`)
}

export function uploadDocument(file: File): Promise<DocumentDetail> {
  const form = new FormData()
  form.append('file', file)
  return request<DocumentDetail>('/documents/upload', { form })
}
