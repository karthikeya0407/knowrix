import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { parseEvent, setAccessToken } from '../api/client'
import { createQueryClient, routes } from '../app'
import { split } from '../ask/Answer'
import { fakeApi, tokens, user } from '../test/fakeApi'

const signedIn = {
  'POST /auth/refresh': () => tokens(),
  'GET /auth/me': () => ({ status: 200, json: user }),
  'GET /documents?limit=1&offset=0': () => ({ status: 200, json: { items: [], total: 3, limit: 1, offset: 0 } }),
}
const noConversations = { 'GET /chat/conversations?limit=50&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 50, offset: 0 } }) }

const ANSWER = 'Business class tickets need written approval from a director.'
const citation = {
  rank: 1,
  chunk_id: 'c1',
  document_id: 'd1',
  document_title: 'Travel policy',
  filename: 'travel-policy.md',
  version_number: 1,
  page_number: 2,
  section: 'Booking',
  quote: 'Business class tickets need written approval from a director.',
  start_char: 70,
  end_char: 132,
  answer_start: 0,
  answer_end: ANSWER.length,
  passage: 'Economy tickets are booked by the travel desk ten days ahead. Business class tickets need written approval from a director.',
  source_status: 'current' as const,
}
const response = (overrides = {}) => ({
  answer: ANSWER,
  status: 'answered',
  citations: [citation],
  segments: [{ text: ANSWER, start: 0, end: ANSWER.length, citations: [1], supported: true }],
  conflicts: [],
  sources: [],
  abstention: null,
  evidence: { level: 'strong', term_coverage: 1, missing_terms: [], unknown_terms: [], scorer: null, thresholds: null, top_score: 0.9 },
  conversation_id: 'c1',
  message_id: 'm2',
  question_message_id: 'm1',
  answer_cached: false,
  cost_usd: null,
  model: 'fake',
  prompt_version: 'v1',
  stop_reason: 'end_turn',
  timings_ms: {},
  uncertainty: {},
  usage: { input_tokens: 1, output_tokens: 1, cache_read_input_tokens: 0, cache_creation_input_tokens: 0 },
  ...overrides,
})

function open(path: string) {
  const router = createMemoryRouter(routes(createQueryClient()), { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

async function askQuestion(text: string) {
  await userEvent.type(await screen.findByLabelText('Your question'), text)
  await userEvent.keyboard('{Enter}')
}

beforeEach(() => setAccessToken(null))

describe('server-sent events', () => {
  it('parses an event block', () => {
    expect(parseEvent('event: delta\ndata: {"text":"Hi"}')).toEqual({ event: 'delta', data: { text: 'Hi' } })
    expect(parseEvent(': a comment only')).toBeNull()
  })
})

describe('asking', () => {
  it('streams the answer, then shows it with its cited passage highlighted beside it', async () => {
    let messages: unknown[] = []
    const api = fakeApi({
      ...signedIn,
      ...noConversations,
      'POST /chat': () => ({
        status: 200,
        events: [
          ['sources', { conversation_id: 'c1', sources: [] }],
          ['delta', { text: 'Business class tickets need ' }],
          ['citation', { source: 1, quote: 'x' }],
          ['delta', { text: 'written approval from a director.' }],
          ['done', response()],
        ],
      }),
      'GET /chat/conversations/c1/messages?limit=100&offset=0': () => ({ status: 200, json: { items: messages, total: messages.length, limit: 100, offset: 0 } }),
    })
    const router = open('/ask')
    expect(await screen.findByRole('heading', { name: 'Ask your documents' })).toBeInTheDocument()
    messages = [
      { id: 'm1', role: 'user', content: 'Who approves business class?', citations: [], status: null, abstention: null, created_at: '', model: null, cost_usd: null, usage: null },
      { id: 'm2', role: 'assistant', content: ANSWER, citations: [citation], status: 'answered', abstention: null, created_at: '', model: null, cost_usd: null, usage: null },
    ]
    await askQuestion('Who approves business class?')
    await waitFor(() => expect(router.state.location.pathname).toBe('/ask/c1'))
    // The streamed answer is replaced by the saved one moment later: query afresh each time.
    await waitFor(() => {
      const sources = screen.getByRole('list', { name: 'Sources' })
      expect(within(sources).getByText('Travel policy, page 2')).toBeInTheDocument()
      expect(sources.querySelector('mark')).toHaveTextContent('Business class tickets need written approval from a director.')
    })
    expect(screen.getByRole('link', { name: 'source 1' })).toHaveAttribute('href', '#source-1')
    const sent = api.calls.find((c) => c.path === '/chat')
    expect(sent?.body).toMatchObject({ question: 'Who approves business class?', stream: true, conversation_id: null })
    expect(sent?.headers.get('Accept')).toBe('text/event-stream')
  })

  it('lights up a passage when its citation number is pointed at', async () => {
    fakeApi({
      ...signedIn,
      ...noConversations,
      'GET /chat/conversations/c1/messages?limit=100&offset=0': () => ({
        status: 200,
        json: {
          items: [
            { id: 'm1', role: 'user', content: 'Who approves?', citations: [], status: null, abstention: null, created_at: '', model: null, cost_usd: null, usage: null },
            { id: 'm2', role: 'assistant', content: ANSWER, citations: [citation], status: 'answered', abstention: null, created_at: '', model: null, cost_usd: null, usage: null },
          ],
          total: 2, limit: 100, offset: 0,
        },
      }),
    })
    open('/ask/c1')
    const cite = await screen.findByRole('link', { name: 'source 1' })
    await userEvent.hover(cite)
    expect(document.getElementById('source-1')).toHaveClass('outline-ink')
    await userEvent.unhover(cite)
    expect(document.getElementById('source-1')).not.toHaveClass('outline-ink')
  })

  it('draws "not found" as an absence with the reason, not as an error', async () => {
    fakeApi({
      ...signedIn,
      ...noConversations,
      'POST /chat': () => ({
        status: 200,
        events: [
          ['sources', { conversation_id: 'c1', sources: [] }],
          ['delta', { text: 'I could not find this in your documents.' }],
          ['done', response({
            answer: 'I could not find this in your documents.',
            status: 'not_found',
            citations: [],
            segments: [],
            abstention: { reason: 'unknown_terms', detail: '' },
            evidence: { level: 'none', term_coverage: 0, missing_terms: [], unknown_terms: ['parental'], scorer: null, thresholds: null, top_score: null },
          })],
        ],
      }),
      'GET /chat/conversations/c1/messages?limit=100&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 100, offset: 0 } }),
    })
    open('/ask')
    await askQuestion('How much parental leave?')
    expect(await screen.findByText('Not found in your documents')).toBeInTheDocument()
    expect(screen.getByText('Your documents never mention some of the words in this question.')).toBeInTheDocument()
    expect(screen.getByText('Words with no match: parental.')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the API message when the answer cannot be written', async () => {
    fakeApi({
      ...signedIn,
      ...noConversations,
      'POST /chat': () => ({
        status: 200,
        events: [
          ['sources', { conversation_id: 'c1', sources: [] }],
          ['error', { code: 'service_unavailable', message: 'Answers are unavailable right now. Try again in a moment.' }],
        ],
      }),
      'GET /chat/conversations/c1/messages?limit=100&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 100, offset: 0 } }),
    })
    open('/ask')
    await askQuestion('Anything?')
    expect(await screen.findByRole('alert')).toHaveTextContent('Answers are unavailable right now. Try again in a moment.')
  })

  it('asks only one document when opened from that document', async () => {
    const api = fakeApi({
      ...signedIn,
      ...noConversations,
      'GET /documents/d1': () => ({ status: 200, json: { id: 'd1', title: 'Travel policy', versions: [] } }),
      'POST /chat': () => ({ status: 200, events: [['sources', { conversation_id: 'c1', sources: [] }], ['done', response()]] }),
      'GET /chat/conversations/c1/messages?limit=100&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 100, offset: 0 } }),
    })
    open('/ask?document=d1')
    expect(await screen.findByText(/Answering only from “Travel policy”/)).toBeInTheDocument()
    await askQuestion('Who approves?')
    await screen.findByRole('list', { name: 'Sources' })
    expect(api.calls.find((c) => c.path === '/chat')?.body).toMatchObject({ filters: { document_ids: ['d1'] } })
  })

  it('points to the documents page when there is nothing to ask', async () => {
    fakeApi({
      ...signedIn,
      ...noConversations,
      'GET /documents?limit=1&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 1, offset: 0 } }),
    })
    open('/ask')
    expect(await screen.findByRole('link', { name: 'Upload a document' })).toHaveAttribute('href', '/documents')
    expect(screen.getByLabelText('Your question')).toBeDisabled()
  })

  it('does not send an empty question', async () => {
    const api = fakeApi({ ...signedIn, ...noConversations })
    open('/ask')
    await userEvent.type(await screen.findByLabelText('Your question'), '   {Enter}')
    expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()
    expect(api.calls.some((c) => c.path === '/chat')).toBe(false)
  })
})

describe('splitting an answer at its citations', () => {
  it('marks unsupported statements of a partly supported answer', () => {
    const content = 'Supported part. Unsupported part.'
    const pieces = split({
      content,
      status: 'partially_supported',
      citations: [],
      segments: [
        { text: 'Supported part.', start: 0, end: 15, citations: [1], supported: true },
        { text: ' Unsupported part.', start: 15, end: content.length, citations: [], supported: false },
      ],
    })
    expect(pieces.map((p) => [p.text, p.ranks, p.unsupported])).toEqual([
      ['Supported part.', [1], false],
      [' Unsupported part.', [], true],
    ])
  })

  it('places citation numbers from stored positions when there are no segments', () => {
    const pieces = split({
      content: 'One. Two.',
      status: 'answered',
      citations: [
        { ...citation, rank: 2, answer_start: 5, answer_end: 9 },
        { ...citation, rank: 1, answer_start: 0, answer_end: 4 },
      ],
    })
    expect(pieces.map((p) => [p.text, p.ranks])).toEqual([
      ['One.', [1]],
      [' Two.', [2]],
    ])
  })
})

describe('a new conversation', () => {
  it('keeps a failed first answer on screen when the address moves to the conversation', async () => {
    fakeApi({
      ...signedIn,
      ...noConversations,
      'POST /chat': () => ({
        status: 200,
        // A server without a model sends the error at once, in the same render as the address.
        instant: true,
        events: [
          ['sources', { conversation_id: 'c1', sources: [] }],
          ['error', { code: 'service_unavailable', message: 'Answers are unavailable right now.' }],
        ],
      }),
      // The server saved the question only: history alone would show no answer.
      'GET /chat/conversations/c1/messages?limit=100&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 100, offset: 0 } }),
    })
    const router = open('/ask')
    await askQuestion('Anything?')
    await waitFor(() => expect(router.state.location.pathname).toBe('/ask/c1'))
    expect(await screen.findByRole('alert')).toHaveTextContent('Answers are unavailable right now.')
    expect(screen.getAllByText('Anything?').length).toBeGreaterThan(0)
  })
})
