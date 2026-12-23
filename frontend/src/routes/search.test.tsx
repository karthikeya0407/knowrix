import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { setAccessToken } from '../api/client'
import { createQueryClient, routes } from '../app'
import { fakeApi, tokens, user } from '../test/fakeApi'
import { marked } from './Search'

const signedIn = {
  'POST /auth/refresh': () => tokens(),
  'GET /auth/me': () => ({ status: 200, json: user }),
  'GET /documents?limit=100&offset=0': () => ({
    status: 200,
    json: { items: [{ id: 'd1', title: 'Travel policy' }], total: 1, limit: 100, offset: 0 },
  }),
}

const result = (chunk: string, rank: number, extra = {}) => ({
  chunk_id: chunk,
  chunk_index: 0,
  content: 'Business class tickets need written approval from a director.',
  content_type: 'text/markdown',
  document_id: 'd1',
  document_title: 'Travel policy',
  filename: 'travel-policy.md',
  page_number: null,
  rank,
  score: 0.8 / rank,
  sources: null,
  start_char: 0,
  end_char: 10,
  token_count: 12,
  version_number: 1,
  metadata: {},
  ...extra,
})
const response = (retriever: string, results: unknown[]) => ({
  status: 200,
  json: { retriever, results, top_k: 10, cached: false, timings_ms: { total: 42 }, fusion: null, model: null, ranking: null, reranking: null },
})

function open(path: string) {
  const router = createMemoryRouter(routes(createQueryClient()), { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => setAccessToken(null))

describe('search', () => {
  it('searches by best match by default and says where each method placed a passage', async () => {
    const api = fakeApi({
      ...signedIn,
      'POST /search/retrieve': () =>
        response('rerank', [result('c1', 1, { sources: { dense: { rank: 2, score: 0.7 }, sparse: { rank: 1, score: 3.1 } } })]),
    })
    const router = open('/search')
    await userEvent.type(await screen.findByLabelText('Words or a question to search for'), 'business approval')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(
      await screen.findByText((_, element) => element?.tagName === 'P' && element.textContent === 'Placed 2nd by meaning, 1st exact words'),
    ).toBeInTheDocument()
    expect(screen.getByText('One passage in 42 ms')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?q=business+approval')
    expect(api.calls.find((c) => c.path === '/search/retrieve')?.body).toMatchObject({ query: 'business approval', top_k: 10, filters: null })
    expect(screen.getAllByText('Business')[0].tagName).toBe('MARK')
  })

  it('sends the chosen method and filters', async () => {
    const api = fakeApi({ ...signedIn, 'POST /search': () => response('sparse', [result('c1', 1)]) })
    open('/search?q=approval&mode=words&document=d1&type=application%2Fpdf&top=5')
    await screen.findByText('One passage in 42 ms')
    expect(api.calls.find((c) => c.path === '/search')?.body).toEqual({
      query: 'approval',
      top_k: 5,
      retriever: 'sparse',
      filters: { content_types: ['application/pdf'], document_ids: ['d1'] },
    })
    expect(screen.getByLabelText('PDF')).toBeChecked()
  })

  it('compares the four methods side by side and lights up the same passage everywhere', async () => {
    const api = fakeApi({
      ...signedIn,
      'POST /search/retrieve': () => response('rerank', [result('c1', 1), result('c2', 2)]),
      'POST /search/hybrid': () => response('hybrid', [result('c2', 1), result('c1', 2)]),
      'POST /search': ({ body }) => response('x', (body as { retriever: string }).retriever === 'dense' ? [result('c1', 1)] : []),
    })
    open('/search?q=approval&view=compare')
    const best = await screen.findByRole('region', { name: 'Best match' })
    await waitFor(() => expect(within(best).getAllByRole('article')).toHaveLength(2))
    const words = screen.getByRole('region', { name: 'Exact words' })
    expect(await within(words).findByText(/No passage matches/)).toBeInTheDocument()
    expect(api.calls.filter((c) => c.path.startsWith('/search'))).toHaveLength(4)

    await userEvent.hover(within(best).getAllByRole('article')[0])
    expect(document.querySelectorAll('article.outline-ink')).toHaveLength(3)
  })

  it('shows the API error when a search is refused', async () => {
    fakeApi({
      ...signedIn,
      'POST /search/retrieve': () => ({ status: 429, json: { error: { code: 'rate_limited', message: 'Too many requests. Try again later.', request_id: 'r', details: [] } } }),
    })
    open('/search?q=approval')
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many requests. Try again later.')
  })
})

describe('highlighting searched words', () => {
  it('marks whole words in any case and skips short and common words', () => {
    render(<p data-testid="p">{marked('The Approval of approvals is approved by the director.', 'the approval by a director')}</p>)
    const marks = Array.from(screen.getByTestId('p').querySelectorAll('mark'), (m) => m.textContent)
    expect(marks).toEqual(['Approval', 'director'])
  })
})
