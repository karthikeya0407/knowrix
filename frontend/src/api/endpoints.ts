/** Typed calls to the API. Shapes come from the generated contract types (schema.ts). */

import { request, setAccessToken, streamEvents, upload } from './client'
import type { StreamEvent } from './client'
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
export type ChatResponse = Schemas['ChatResponse']
export type Citation = Schemas['CitationResponse']
export type Segment = Schemas['SegmentResponse']
export type Source = Schemas['app__schemas__chat__SourceResponse']
export type Conflict = Schemas['ConflictResponse']
export type Abstention = Schemas['AbstentionResponse']
export type Message = Schemas['MessageResponse']
export type Conversation = Schemas['ConversationResponse']
export type ConversationList = Schemas['ConversationListResponse']
export type MessageList = Schemas['MessageListResponse']

export async function signIn(email: string, password: string): Promise<void> {
  // "cookie": the refresh token goes into an HttpOnly cookie and never reaches this code.
  const tokens = await request<Tokens>('/auth/login', {
    json: { email, password, session: 'cookie' },
    auth: false,
  })
  setAccessToken(tokens.access_token)
}

export async function register(email: string, password: string, fullName: string, inviteCode = ''): Promise<void> {
  await request<User>('/auth/register', {
    json: { email, password, full_name: fullName.trim() || null, invite_code: inviteCode.trim() || null },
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

/** Change the password: every session ends, and this browser gets a new one. */
export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  const tokens = await request<Tokens>('/auth/password', {
    json: { current_password: currentPassword, new_password: newPassword, session: 'cookie' },
  })
  setAccessToken(tokens.access_token)
}

/** End every session of the account, this browser's included. */
export async function signOutEverywhere(): Promise<void> {
  try {
    await request<void>('/auth/logout-everywhere', { method: 'POST' })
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

export function listConversations(limit = 50): Promise<ConversationList> {
  return request<ConversationList>(`/chat/conversations?limit=${limit}&offset=0`)
}

export function listMessages(conversationId: string, limit = 100): Promise<MessageList> {
  return request<MessageList>(`/chat/conversations/${conversationId}/messages?limit=${limit}&offset=0`)
}

export type AskEvents = {
  sources: (conversationId: string, sources: Source[]) => void
  delta: (text: string) => void
  citation: () => void
  done: (response: ChatResponse) => void
  error: (message: string) => void
}

/** Ask a question; the answer streams in through the handlers. */
export function ask(
  question: string,
  options: { conversationId?: string; documentId?: string; signal?: AbortSignal },
  on: AskEvents,
): Promise<void> {
  const body = {
    question,
    stream: true,
    conversation_id: options.conversationId ?? null,
    filters: options.documentId ? { document_ids: [options.documentId] } : null,
  }
  return streamEvents(
    '/chat',
    body,
    ({ event, data }: StreamEvent) => {
      const payload = data as Record<string, unknown>
      if (event === 'sources') on.sources(String(payload.conversation_id), payload.sources as Source[])
      else if (event === 'delta') on.delta(String(payload.text ?? ''))
      else if (event === 'citation') on.citation()
      else if (event === 'done') on.done(data as ChatResponse)
      else if (event === 'error') on.error(String(payload.message ?? 'The answer could not be written.'))
    },
    options.signal,
  )
}

export type SearchResponse = Schemas['SearchResponse']
export type SearchResult = Schemas['SearchResultResponse']
export type SearchMode = 'best' | 'meaning' | 'words' | 'combined'
export type SearchFilters = { contentTypes?: string[]; documentId?: string }

/** One search, by the method the person chose (the API has three endpoints for four modes). */
export function search(
  mode: SearchMode,
  query: string,
  topK: number,
  filters: SearchFilters,
  signal?: AbortSignal,
): Promise<SearchResponse> {
  const chosen = {
    ...(filters.contentTypes?.length ? { content_types: filters.contentTypes } : {}),
    ...(filters.documentId ? { document_ids: [filters.documentId] } : {}),
  }
  const body = { query, top_k: topK, filters: Object.keys(chosen).length ? chosen : null }
  if (mode === 'best') return request<SearchResponse>('/search/retrieve', { json: body, signal })
  if (mode === 'combined') return request<SearchResponse>('/search/hybrid', { json: body, signal })
  return request<SearchResponse>('/search', {
    json: { ...body, retriever: mode === 'meaning' ? 'dense' : 'sparse' },
    signal,
  })
}

// ----- Administration (Frontend Phase 5) -----
export type Dataset = Schemas['DatasetResponse']
export type DatasetList = Schemas['DatasetListResponse']
export type Run = Schemas['RunResponse']
export type RunDetail = Schemas['RunDetailResponse']
export type RunList = Schemas['RunListResponse']
export type RunResult = Schemas['ResultResponse']
export type ResultList = Schemas['ResultListResponse']
export type Comparison = Schemas['ComparisonResponse']
export type MetricComparison = Schemas['MetricComparisonResponse']
export type RunCreate = Schemas['RunCreateRequest']
export type DatasetCreate = Schemas['DatasetCreateRequest']
export type Job = Schemas['JobResponse']
export type JobList = Schemas['JobListResponse']
export type WorkerStatus = Schemas['WorkerStatusResponse']

/** The run summary the API stores in `metrics` (app/evaluation/metrics.py `summarise`). */
export type RunSummary = {
  metrics?: Record<string, { mean: number; questions: number }>
  questions?: { total: number; scored: number; failed: number; judge_failed: number }
  by_tag?: Record<string, { questions: number; metrics: Record<string, { mean: number; questions: number }> }>
  abstention?: { answerable: number; answerable_withheld: number; unanswerable: number; unanswerable_withheld: number }
  latency_ms?: { p50: number; p95: number }
}

export type SystemStats = {
  cache?: { backend: string; [counter: string]: unknown }
  rate_limits?: { enabled: boolean; rules: Record<string, string>; rejected: Record<string, number>; errors: number }
  database_pool?: { size: number; checked_out: number; overflow: number; max_overflow: number }
}

export const listDatasets = () => request<DatasetList>('/evaluation/datasets?limit=100&offset=0')
export const createDataset = (body: DatasetCreate) => request<Dataset>('/evaluation/datasets', { json: body })
export const listRuns = (datasetId?: string) =>
  request<RunList>(`/evaluation/runs?limit=100&offset=0${datasetId ? `&dataset_id=${datasetId}` : ''}`)
export const startRun = (body: RunCreate) => request<RunDetail>('/evaluation/run', { json: body })
export const getRun = (id: string) => request<RunDetail>(`/evaluation/runs/${id}`)
export const listResults = (id: string, limit: number, offset: number) =>
  request<ResultList>(`/evaluation/runs/${id}/results?limit=${limit}&offset=${offset}`)
export const compareRuns = (baseline: string, candidate: string) =>
  request<Comparison>(`/evaluation/compare?baseline=${baseline}&candidate=${candidate}`)
export const listJobs = (filter: { deadLetters?: boolean; status?: string }) =>
  request<JobList>(
    `/jobs?limit=50&offset=0${filter.deadLetters ? '&dead_letters=true' : ''}${filter.status ? `&status=${filter.status}` : ''}`,
  )
export const retryJob = (id: string) => request<Job>(`/jobs/${id}/retry`, { method: 'POST' })
export const getWorkers = () => request<WorkerStatus>('/jobs/workers')
export const getSystemStats = () => request<SystemStats>('/system/stats')
