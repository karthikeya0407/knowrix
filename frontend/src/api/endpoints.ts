/** Typed calls to the API. Shapes come from the generated contract types (schema.ts). */

import { request, setAccessToken, upload } from './client'
import type { components } from './schema'

type Schemas = components['schemas']
export type User = Schemas['UserResponse']
export type Document = Schemas['DocumentResponse']
export type DocumentDetail = Schemas['DocumentDetailResponse']
export type DocumentVersion = Schemas['DocumentVersionResponse']
export type DocumentList = Schemas['DocumentListResponse']
export type DocumentStatus = Schemas['DocumentStatus']
export type DocumentProgress = Schemas['DocumentStatusResponse']
export type ProcessingJob = Schemas['ProcessingJobResponse']
export type DocumentContent = Schemas['DocumentContentResponse']
export type DocumentBlock = Schemas['DocumentBlockResponse']
export type DocumentChunks = Schemas['DocumentChunksResponse']
export type Chunk = Schemas['ChunkResponse']
type Tokens = Schemas['TokenResponse']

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

const form = (file: File) => {
  const data = new FormData()
  data.append('file', file)
  return data
}

export function uploadDocument(
  file: File,
  onProgress: (fraction: number) => void = () => {},
  signal?: AbortSignal,
): Promise<DocumentDetail> {
  return upload<DocumentDetail>('/documents/upload', form(file), onProgress, signal)
}

export function uploadVersion(
  id: string,
  file: File,
  onProgress: (fraction: number) => void = () => {},
): Promise<DocumentDetail> {
  return upload<DocumentDetail>(`/documents/${id}/versions`, form(file), onProgress)
}

export function getDocument(id: string): Promise<DocumentDetail> {
  return request<DocumentDetail>(`/documents/${id}`)
}

export function getProgress(id: string): Promise<DocumentProgress> {
  return request<DocumentProgress>(`/documents/${id}/status`)
}

export function processAgain(id: string): Promise<DocumentProgress> {
  return request<DocumentProgress>(`/documents/${id}/process`, { method: 'POST' })
}

export function getContent(id: string, limit: number, offset = 0): Promise<DocumentContent> {
  return request<DocumentContent>(`/documents/${id}/content?limit=${limit}&offset=${offset}`)
}

export function getChunks(id: string, limit: number, offset = 0): Promise<DocumentChunks> {
  return request<DocumentChunks>(`/documents/${id}/chunks?limit=${limit}&offset=${offset}`)
}

export function deleteDocument(id: string): Promise<void> {
  return request<void>(`/documents/${id}`, { method: 'DELETE' })
}
