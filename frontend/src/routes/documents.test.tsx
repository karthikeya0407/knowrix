import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { setAccessToken, upload } from '../api/client'
import { createQueryClient, routes } from '../app'
import { apiError, fakeApi, fakeUploads, tokens, user } from '../test/fakeApi'

const signedIn = {
  'POST /auth/refresh': () => tokens(),
  'GET /auth/me': () => ({ status: 200, json: user }),
}
const empty = { 'GET /documents?limit=25&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 25, offset: 0 } }) }

const version = (n: number) => ({
  id: `v${n}`,
  version_number: n,
  content_hash: 'h',
  file_size_bytes: 2048 * n,
  page_count: 3,
  created_at: '2026-12-20T10:00:00Z',
})
const detail = (status = 'ready', versions = [version(1)]) => ({
  id: 'd1',
  owner_id: user.id,
  title: 'Employee handbook',
  original_filename: 'handbook.pdf',
  content_type: 'application/pdf',
  status,
  created_at: '2026-12-20T10:00:00Z',
  updated_at: '2026-12-20T10:01:00Z',
  versions,
})
const job = (job_type: string, status: string, extra = {}) => ({
  id: `${job_type}-${status}`,
  job_type,
  status,
  attempts: 1,
  error_code: null,
  error_message: null,
  created_at: '2026-12-20T10:00:00Z',
  started_at: null,
  finished_at: null,
  next_attempt_at: null,
  ...extra,
})
const progress = (status: string, jobs: unknown[] = [], processing_error: string | null = null) => ({
  status: 200,
  json: { id: 'd1', status, jobs, processing_error, updated_at: '2026-12-20T10:01:00Z' },
})
const content = {
  status: 200,
  json: {
    document_id: 'd1',
    version_number: 1,
    page_count: 2,
    metadata: {},
    total: 3,
    limit: 100,
    offset: 0,
    blocks: [
      { block_index: 0, kind: 'heading', text: 'Holidays', page_number: 1, section: null, start_char: 0, end_char: 8 },
      { block_index: 1, kind: 'paragraph', text: 'Everyone gets 25 days.', page_number: 1, section: 'Holidays', start_char: 9, end_char: 31 },
      { block_index: 2, kind: 'paragraph', text: 'Carry over five days.', page_number: 2, section: 'Holidays', start_char: 32, end_char: 53 },
    ],
  },
}

function open(path: string) {
  const router = createMemoryRouter(routes(createQueryClient()), { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => setAccessToken(null))

describe('uploading', () => {
  it('uploads several files one after another with progress, and refuses unsupported ones at once', async () => {
    const api = fakeApi({ ...signedIn, ...empty })
    const uploads = fakeUploads({
      '/documents/upload': () => ({ status: 201, json: detail('uploaded') }),
    })
    open('/documents')
    await screen.findByText('Upload your first document')
    const files = [
      new File(['# A'], 'a.md', { type: 'text/markdown' }),
      new File(['MZ'], 'setup.exe', { type: 'application/octet-stream' }),
      new File(['# B'], 'b.md', { type: 'text/markdown' }),
    ]
    await userEvent.upload(screen.getByLabelText('Choose documents to upload'), files, { applyAccept: false })
    const list = screen.getByRole('region', { name: 'Uploads' })
    expect(within(list).getByText(/reads PDF, Word/)).toBeInTheDocument()
    await waitFor(() => expect(within(list).getAllByRole('link', { name: 'Open document' })).toHaveLength(2))
    expect(uploads.calls.map((c) => (c.body as FormData).get('file') as File).map((f) => f.name)).toEqual(['a.md', 'b.md'])
    expect(uploads.calls[0].headers.Authorization).toBe('Bearer access-1')
    expect(api.calls.filter((c) => c.path.startsWith('/documents?')).length).toBeGreaterThan(1)
  })

  it('refuses a file over 25 MB before sending it', async () => {
    fakeApi({ ...signedIn, ...empty })
    const uploads = fakeUploads({})
    open('/documents')
    await screen.findByText('Upload your first document')
    const big = new File(['x'], 'huge.pdf', { type: 'application/pdf' })
    Object.defineProperty(big, 'size', { value: 30 * 1024 * 1024 })
    await userEvent.upload(screen.getByLabelText('Choose documents to upload'), big)
    expect(await screen.findByText('The file is 30 MB; the limit is 25 MB.')).toBeInTheDocument()
    expect(uploads.calls).toHaveLength(0)
  })

  it('shows the API reason when an upload is refused', async () => {
    fakeApi({ ...signedIn, ...empty })
    fakeUploads({
      '/documents/upload': () => apiError(413, 'quota_exceeded', 'Your storage is full: delete documents to make room.'),
    })
    open('/documents')
    await screen.findByText('Upload your first document')
    await userEvent.upload(screen.getByLabelText('Choose documents to upload'), new File(['# A'], 'a.md'))
    expect(await screen.findByText('Your storage is full: delete documents to make room.')).toBeInTheDocument()
  })

  it('refreshes the session once if an upload meets an expired token', async () => {
    let refreshed = false
    fakeApi({ 'POST /auth/refresh': () => ((refreshed = true), tokens('access-2')) })
    const uploads = fakeUploads({
      '/documents/upload': ({ headers }) =>
        headers.Authorization === 'Bearer access-2' ? { status: 201, json: detail('uploaded') } : { status: 401, json: {} },
    })
    setAccessToken('expired')
    const fractions: number[] = []
    const result = await upload<{ id: string }>('/documents/upload', new FormData(), (f) => fractions.push(f))
    expect(result.id).toBe('d1')
    expect(refreshed).toBe(true)
    expect(uploads.calls).toHaveLength(2)
    expect(fractions).toContain(0.5)
  })
})

describe('the document page', () => {
  it('opens from the list and shows the text with page markers in the documents’ voice', async () => {
    fakeApi({
      ...signedIn,
      'GET /documents?limit=25&offset=0': () => ({ status: 200, json: { items: [detail()], total: 1, limit: 25, offset: 0 } }),
      'GET /documents/d1': () => ({ status: 200, json: detail() }),
      'GET /documents/d1/status': () => progress('ready'),
      'GET /documents/d1/content?limit=100&offset=0': () => content,
    })
    open('/documents')
    await userEvent.click(await screen.findByRole('link', { name: 'Employee handbook' }))
    expect(await screen.findByRole('heading', { name: 'Employee handbook', level: 1 })).toBeInTheDocument()
    expect(screen.getByText('handbook.pdf, PDF, 3 pages')).toBeInTheDocument()
    expect(screen.getByText(/Knowrix can answer questions from this document/)).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Holidays', level: 3 })).toBeInTheDocument()
    expect(screen.getByText('Everyone gets 25 days.')).toHaveClass('passage')
    expect(screen.getByText('Page 1')).toBeInTheDocument()
    expect(screen.getByText('Page 2')).toBeInTheDocument()
  })

  it('moves between tabs with the arrow keys and lists pieces and versions', async () => {
    fakeApi({
      ...signedIn,
      'GET /documents/d1': () => ({ status: 200, json: detail('ready', [version(1), version(2)]) }),
      'GET /documents/d1/status': () => progress('ready'),
      'GET /documents/d1/content?limit=100&offset=0': () => content,
      'GET /documents/d1/chunks?limit=20&offset=0': () => ({
        status: 200,
        json: {
          document_id: 'd1', version_number: 2, chunking: {}, total: 1, limit: 20, offset: 0,
          chunks: [{ chunk_index: 0, content: 'Everyone gets 25 days.', token_count: 8, page_number: 1, start_char: 0, end_char: 22, metadata: {} }],
        },
      }),
    })
    open('/documents/d1')
    const text = await screen.findByRole('tab', { name: 'Text' })
    text.focus()
    await userEvent.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Search pieces' })).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByText('Piece 1, page 1, about 6 words')).toBeInTheDocument()
    await userEvent.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Versions (2)' })).toHaveFocus()
    const rows = screen.getAllByRole('row')
    expect(rows[1]).toHaveTextContent('Version 2answers use this one')
    expect(rows[2]).toHaveTextContent('2 KB')
  })

  it('follows processing step by step and shows the text when it is ready', async () => {
    let checks = 0
    fakeApi({
      ...signedIn,
      'GET /documents/d1': () => ({ status: 200, json: detail(checks > 1 ? 'ready' : 'processing') }),
      'GET /documents/d1/status': () => {
        checks += 1
        return checks > 1
          ? progress('ready', [job('ingestion', 'succeeded'), job('embedding', 'succeeded')])
          : progress('processing', [job('ingestion', 'succeeded'), job('embedding', 'running')])
      },
      'GET /documents/d1/content?limit=100&offset=0': () => content,
    })
    open('/documents/d1')
    expect(await screen.findByText('Reading the text: done')).toBeInTheDocument()
    expect(screen.getByText('Preparing it for questions: in progress')).toBeInTheDocument()
    expect(screen.getByText(/text appears here once/)).toBeInTheDocument()
    expect(await screen.findByText('Everyone gets 25 days.', {}, { timeout: 4000 })).toBeInTheDocument()
  })

  it('explains a failure and reads the document again on request', async () => {
    const api = fakeApi({
      ...signedIn,
      'GET /documents/d1': () => ({ status: 200, json: detail('failed') }),
      'GET /documents/d1/status': () =>
        progress('failed', [job('ingestion', 'failed', { error_message: 'The PDF is password-protected.' })], 'The PDF is password-protected.'),
      'POST /documents/d1/process': () => progress('processing', [job('ingestion', 'queued')]),
    })
    open('/documents/d1')
    expect(await screen.findByText('The PDF is password-protected.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Read it again' }))
    expect(await screen.findByText('Reading the text: waiting')).toBeInTheDocument()
    expect(api.calls.some((c) => c.method === 'POST' && c.path === '/documents/d1/process')).toBe(true)
  })

  it('uploads a new version', async () => {
    fakeApi({
      ...signedIn,
      'GET /documents/d1': () => ({ status: 200, json: detail() }),
      'GET /documents/d1/status': () => progress('ready'),
      'GET /documents/d1/content?limit=100&offset=0': () => content,
    })
    const uploads = fakeUploads({
      '/documents/d1/versions': () => ({ status: 201, json: detail('uploaded', [version(1), version(2)]) }),
    })
    open('/documents/d1')
    await screen.findByRole('heading', { level: 1 })
    await userEvent.upload(screen.getByLabelText('Choose the new version’s file'), new File(['%PDF'], 'handbook-2027.pdf'))
    expect(await screen.findByText('Version 2 uploaded. Knowrix is reading it.')).toBeInTheDocument()
    expect(uploads.calls[0].url).toBe('/documents/d1/versions')
  })

  it('asks before deleting, then returns to the list', async () => {
    const api = fakeApi({
      ...signedIn,
      ...empty,
      'GET /documents/d1': () => ({ status: 200, json: detail() }),
      'GET /documents/d1/status': () => progress('ready'),
      'GET /documents/d1/content?limit=100&offset=0': () => content,
      'DELETE /documents/d1': () => ({ status: 204 }),
    })
    const router = open('/documents/d1')
    await userEvent.click(await screen.findByRole('button', { name: 'Delete document' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete “Employee handbook”?' })
    expect(dialog).toHaveTextContent('This cannot be undone.')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Keep document' }))
    expect(api.calls.some((c) => c.method === 'DELETE')).toBe(false)

    await userEvent.click(screen.getByRole('button', { name: 'Delete document' }))
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete document' }))
    expect(await screen.findByText('Deleted “Employee handbook”.')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/documents')
  })

  it('says plainly when a document does not exist', async () => {
    fakeApi({
      ...signedIn,
      'GET /documents/missing': () => apiError(404, 'not_found', 'Document not found.'),
      'GET /documents/missing/status': () => apiError(404, 'not_found', 'Document not found.'),
    })
    open('/documents/missing')
    expect(await screen.findByRole('heading', { name: 'This document does not exist' })).toBeInTheDocument()
  })
})
