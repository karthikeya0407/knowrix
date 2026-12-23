import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { setAccessToken } from '../api/client'
import { createQueryClient, routes } from '../app'
import { fakeApi, tokens, user } from '../test/fakeApi'

const admin = { ...user, role: 'administrator' }
const as = (who: typeof user) => ({
  'POST /auth/refresh': () => tokens(),
  'GET /auth/me': () => ({ status: 200, json: who }),
})

const summary = (metrics: Record<string, number>, extra = {}) => ({
  metrics: Object.fromEntries(Object.entries(metrics).map(([k, v]) => [k, { mean: v, questions: 70 }])),
  questions: { total: 100, scored: 100, failed: 0, judge_failed: 0 },
  by_tag: {},
  ...extra,
})
const run = (id: string, label: string, created: string, mode = 'retrieval', metrics = summary({ 'recall@5': 0.786, mrr: 0.667 })) => ({
  id,
  label,
  mode,
  status: 'succeeded',
  dataset_id: 's1',
  dataset_name: 'knowrix-docs-golden',
  dataset_version: 1,
  questions: 100,
  questions_done: 100,
  simulated: mode === 'answers',
  cost_usd: 0,
  max_cost_usd: null,
  error_message: null,
  created_at: created,
  started_at: created,
  finished_at: created,
  metrics,
})
const datasets = {
  'GET /evaluation/datasets?limit=100&offset=0': () => ({
    status: 200,
    json: { items: [{ id: 's1', name: 'knowrix-docs-golden', version: 1, questions: 100, unanswerable: 30, content_hash: 'h', description: null, created_at: '' }], total: 1, limit: 100, offset: 0 },
  }),
}
const runs = {
  'GET /evaluation/runs?limit=100&offset=0': () => ({
    status: 200,
    json: {
      items: [
        run('r2', 'rerank', '2026-12-22T21:44:30Z'),
        run('r1', 'hybrid', '2026-12-22T21:44:00Z', 'retrieval', summary({ 'recall@5': 0.721 })),
        run('r3', 'answers', '2026-12-22T21:45:00Z', 'answers', summary({ abstention_accuracy: 0.91 })),
      ],
      total: 3, limit: 100, offset: 0,
    },
  }),
}

function open(path: string) {
  const router = createMemoryRouter(routes(createQueryClient()), { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => setAccessToken(null))

describe('administration', () => {
  it('is explained, not shown, to ordinary users', async () => {
    fakeApi(as(user))
    open('/evaluation')
    expect(await screen.findByRole('heading', { name: 'This page is for administrators' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Evaluation' })).not.toBeInTheDocument()
  })

  it('lists runs with a headline result and compares two, the older as the baseline', async () => {
    fakeApi({ ...as(admin), ...datasets, ...runs })
    const router = open('/evaluation')
    expect(await screen.findByText('Evidence found in the top 5: 0.786')).toBeInTheDocument()
    expect(screen.getByText('Right decision to answer or not: 0.910')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Evaluation' })).toBeInTheDocument()
    await userEvent.click(screen.getByLabelText('Choose rerank for comparison'))
    await userEvent.click(screen.getByLabelText('Choose hybrid for comparison'))
    await userEvent.click(screen.getByRole('button', { name: 'Compare the two chosen runs' }))
    expect(router.state.location.search).toBe('?baseline=r1&candidate=r2')
  })

  it('shows a comparison with verdicts in words and the interval of each change', async () => {
    fakeApi({
      ...as(admin),
      'GET /evaluation/compare?baseline=r1&candidate=r2': () => ({
        status: 200,
        json: {
          baseline: run('r1', 'hybrid', ''),
          candidate: run('r2', 'rerank', ''),
          metrics: [
            { metric: 'recall@5', baseline: 0.721, candidate: 0.786, difference: 0.064, ci_low: -0.014, ci_high: 0.148, better: 11, same: 55, worse: 4, questions: 70, verdict: 'no_clear_change' },
            { metric: 'recall@3', baseline: 0.583, candidate: 0.681, difference: 0.098, ci_low: 0.012, ci_high: 0.188, better: 13, same: 52, worse: 5, questions: 70, verdict: 'improved' },
          ],
          changed_settings: { 'retrieval.retriever': ['hybrid', 'rerank'] },
          warnings: [],
        },
      }),
    })
    open('/evaluation/compare?baseline=r1&candidate=r2')
    const rows = await screen.findAllByRole('row')
    expect(rows[1]).toHaveTextContent('Evidence found in the top 3')
    expect(rows[1]).toHaveTextContent('+0.098 (+0.012 to +0.188)')
    expect(within(rows[1]).getByText('Better')).toBeInTheDocument()
    expect(within(rows[2]).getByText('No clear change')).toBeInTheDocument()
    expect(screen.getByText('"hybrid" before, "rerank" after')).toBeInTheDocument()
  })

  it('shows a run’s results, its abstention decisions and each question', async () => {
    fakeApi({
      ...as(admin),
      'GET /evaluation/runs/r3': () => ({
        status: 200,
        json: { ...run('r3', 'answers', '2026-12-22T21:45:00Z', 'answers', summary({ abstention_accuracy: 0.91, context_recall: 0.84 }, { abstention: { answerable: 70, answerable_withheld: 4, unanswerable: 30, unanswerable_withheld: 25 }, latency_ms: { p50: 480, p95: 650 } })), config: {}, corpus: {} },
      }),
      'GET /evaluation/runs/r3/results?limit=25&offset=0': () => ({
        status: 200,
        json: {
          items: [{ question_id: 'q1', question: 'Who approves travel?', answerable: true, abstained: false, tags: ['travel'], metrics: { context_recall: 1, abstention_accuracy: 1 }, details: {}, error_message: null, latency_ms: 400, cost_usd: null }],
          total: 1, limit: 25, offset: 0,
        },
      }),
    })
    open('/evaluation/runs/r3')
    expect(await screen.findByText('Finished: 100 of 100 questions')).toBeInTheDocument()
    expect(screen.getByText(/stand-in model/)).toBeInTheDocument()
    expect(screen.getByText(/declined 25 of 30 questions that the documents do not answer, and wrongly declined 4 of 70/)).toBeInTheDocument()
    expect(screen.getByRole('rowheader', { name: /Right decision to answer or not/ })).toBeInTheDocument()
    expect(await screen.findByText('Who approves travel?')).toBeInTheDocument()
    expect(screen.getByText('Answered')).toHaveClass('text-proof')
  })

  it('starts a run with the chosen settings and opens it', async () => {
    const api = fakeApi({
      ...as(admin),
      ...datasets,
      'GET /evaluation/runs?limit=100&offset=0': () => ({ status: 200, json: { items: [], total: 0, limit: 100, offset: 0 } }),
      'POST /evaluation/run': () => ({ status: 202, json: { ...run('r9', 'try', ''), status: 'queued', config: {}, corpus: {} } }),
      'GET /evaluation/runs/r9': () => ({ status: 200, json: { ...run('r9', 'try', '2026-12-23T10:00:00Z'), status: 'queued', questions_done: 0, config: {}, corpus: {} } }),
    })
    const router = open('/evaluation')
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Search' }), 'hybrid')
    await userEvent.type(screen.getByRole('textbox', { name: 'Label' }), 'try hybrid')
    await userEvent.click(screen.getByRole('button', { name: 'Start run' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/evaluation/runs/r9'))
    expect(api.calls.find((c) => c.path === '/evaluation/run')?.body).toMatchObject({
      dataset_id: 's1', mode: 'retrieval', retriever: 'hybrid', label: 'try hybrid', judge: false, max_cost_usd: null,
    })
  })

  it('adds a question set from a JSON file and refuses a file that is not one', async () => {
    const api = fakeApi({
      ...as(admin),
      ...datasets,
      ...runs,
      'POST /evaluation/datasets': () => ({ status: 201, json: { id: 's2', name: 'mine', version: 1, questions: 1, unanswerable: 0, content_hash: 'h', description: null, created_at: '' } }),
    })
    open('/evaluation')
    const input = await screen.findByLabelText('Choose a question set file')
    await userEvent.upload(input, new File(['not json'], 'broken.json', { type: 'application/json' }))
    expect(await screen.findByText('The file is not valid JSON.')).toBeInTheDocument()
    const set = { name: 'mine', questions: [{ id: 'q1', question: 'Who?', answerable: true, evidence: [], tags: [] }] }
    await userEvent.upload(input, new File([JSON.stringify(set)], 'mine.json', { type: 'application/json' }))
    expect(await screen.findByText('Added “mine”, version 1, with 1 questions.')).toBeInTheDocument()
    expect(api.calls.find((c) => c.path === '/evaluation/datasets' && c.method === 'POST')?.body).toMatchObject(set)
  })

  it('shows workers and retries a job that failed for good', async () => {
    const api = fakeApi({
      ...as(admin),
      'GET /jobs/workers': () => ({
        status: 200,
        json: {
          backend: 'celery',
          workers: [{ name: 'celery@host', queues: ['ingestion', 'embedding'], active: 1, concurrency: 2, processed: 40, pid: 1, active_tasks: [] }],
          queues: { ingestion: 0 },
          jobs: { ingestion: { succeeded: 40, failed: 1 } },
          dead_letters: 1,
          error: null,
        },
      }),
      'GET /jobs?limit=50&offset=0&dead_letters=true': () => ({
        status: 200,
        json: {
          items: [{ id: 'j1', document_id: 'd1', version_number: 2, job_type: 'embedding', status: 'failed', attempts: 3, error_code: 'embedding_failed', error_message: 'The model could not be loaded.', created_at: '', dispatched_at: null, started_at: null, finished_at: null, heartbeat_at: null, next_attempt_at: null, dead_lettered_at: '2026-12-23T09:00:00Z' }],
          total: 1, limit: 50, offset: 0,
        },
      }),
      'GET /system/stats': () => ({ status: 200, json: { cache: { backend: 'redis', kinds: { search: { hits: 3, misses: 1, hit_rate: 0.75 } }, errors: 0 }, rate_limits: { enabled: false, rules: {}, rejected: {}, errors: 0 }, database_pool: { size: 5, checked_out: 1, overflow: 0, max_overflow: 10 } } }),
      'POST /jobs/j1/retry': () => ({ status: 202, json: {} }),
    })
    open('/operations')
    expect(await screen.findByText('1 worker is running.')).toBeInTheDocument()
    expect(screen.getByText('Reading jobs: succeeded 40, failed 1')).toBeInTheDocument()
    expect(await screen.findByText(/The model could not be loaded/)).toBeInTheDocument()
    expect(screen.getByText('redis: search 3 hits, 1 misses')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Sent again')).toBeInTheDocument()
    expect(api.calls.some((c) => c.method === 'POST' && c.path === '/jobs/j1/retry')).toBe(true)
  })
})
