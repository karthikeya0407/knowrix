import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { getRun, listResults } from '../api/endpoints'
import type { RunSummary } from '../api/endpoints'
import { AdminOnly } from '../admin/AdminOnly'
import { RUN_STATUS, metricName, score, sortMetrics } from '../admin/metrics'
import { ErrorNote } from '../components/ui'
import { dateTimes } from '../documents/files'

const PAGE = 25

export function RunPage() {
  return (
    <AdminOnly>
      <RunDetails />
    </AdminOnly>
  )
}

function RunDetails() {
  const { runId = '' } = useParams()
  const run = useQuery({
    queryKey: ['evaluation', 'run', runId],
    queryFn: () => getRun(runId),
    refetchInterval: (query) => (query.state.data?.status === 'queued' || query.state.data?.status === 'running' ? 2000 : false),
  })
  if (run.isPending) return <p role="status" className="text-graphite">Loading the run…</p>
  if (run.isError) return <ErrorNote error={run.error} />

  const detail = run.data
  const summary = detail.metrics as RunSummary
  const status = RUN_STATUS[detail.status] ?? { label: detail.status, tone: '' }
  const metrics = summary.metrics ?? {}
  const keys = sortMetrics(Object.keys(metrics))
  const percent = detail.questions ? Math.round((detail.questions_done / detail.questions) * 100) : 0

  return (
    <article className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <Link to="/evaluation" className="self-start text-graphite underline underline-offset-4 hover:text-ink">
          All runs
        </Link>
        <h1 className="text-2xl font-bold">{detail.label || (detail.mode === 'answers' ? 'Answers run' : 'Retrieval run')}</h1>
        <p className="text-graphite">
          {detail.mode === 'answers' ? 'Answers' : 'Finding evidence'} on {detail.dataset_name} version {detail.dataset_version}
          {detail.simulated ? ', with the stand-in model (scores of the answers are not meaningful)' : ''}. Started{' '}
          {dateTimes.format(new Date(detail.created_at))}.
        </p>
      </div>

      <section aria-label="Progress" className="flex flex-col gap-2 bg-sheet px-5 py-4" aria-live="polite">
        <p className={`font-bold ${status.tone}`}>
          {status.label}
          {detail.questions > 0 ? `: ${detail.questions_done} of ${detail.questions} questions` : ''}
        </p>
        {(detail.status === 'queued' || detail.status === 'running') && (
          <progress max={100} value={percent} aria-label="Questions done" className="h-1.5 w-full max-w-md appearance-none overflow-hidden bg-rule [&::-moz-progress-bar]:bg-ink [&::-webkit-progress-bar]:bg-rule [&::-webkit-progress-value]:bg-ink" />
        )}
        {detail.error_message && <p className="text-pencil">{detail.error_message}</p>}
        <p className="text-sm text-graphite">
          Cost so far ${detail.cost_usd.toFixed(4)}
          {detail.max_cost_usd ? ` of a $${detail.max_cost_usd.toFixed(2)} limit` : ''}
          {summary.latency_ms ? `; time per question ${Math.round(summary.latency_ms.p50)} ms typical, ${Math.round(summary.latency_ms.p95)} ms slowest 5%` : ''}
        </p>
      </section>

      {keys.length > 0 && (
        <section aria-labelledby="metrics-title" className="flex flex-col gap-3">
          <h2 id="metrics-title" className="text-xl font-bold">
            Results
          </h2>
          <div className="overflow-x-auto bg-sheet">
            <table className="w-full text-left">
              <thead className="border-b border-rule text-sm text-graphite">
                <tr>
                  <th scope="col" className="px-5 py-3 font-normal">Measure</th>
                  <th scope="col" className="px-5 py-3 text-right font-normal">Score (0 to 1)</th>
                  <th scope="col" className="px-5 py-3 text-right font-normal">Questions</th>
                </tr>
              </thead>
              <tbody>
                {keys.map((key) => (
                  <tr key={key} className="border-b border-rule last:border-b-0">
                    <th scope="row" className="px-5 py-2.5 text-left font-normal">
                      {metricName(key)} <span className="text-sm text-graphite">{key}</span>
                    </th>
                    <td className="px-5 py-2.5 text-right font-bold">{score(metrics[key].mean)}</td>
                    <td className="px-5 py-2.5 text-right text-graphite">{metrics[key].questions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {summary.abstention && (
            <p className="max-w-[68ch] text-graphite">
              Knowrix declined {summary.abstention.unanswerable_withheld} of {summary.abstention.unanswerable} questions
              that the documents do not answer, and wrongly declined {summary.abstention.answerable_withheld} of{' '}
              {summary.abstention.answerable} that they do.
            </p>
          )}
          {summary.questions && summary.questions.failed > 0 && (
            <p className="text-pencil">{summary.questions.failed} questions failed and are left out of the scores.</p>
          )}
        </section>
      )}

      {detail.status !== 'queued' && <Results runId={runId} keys={keys.slice(0, 3)} />}
    </article>
  )
}

function Results({ runId, keys }: { runId: string; keys: string[] }) {
  const [page, setPage] = useState(0)
  const results = useQuery({
    queryKey: ['evaluation', 'run', runId, 'results', page],
    queryFn: () => listResults(runId, PAGE, page * PAGE),
    placeholderData: keepPreviousData,
  })
  if (results.isError) return <ErrorNote error={results.error} />
  if (!results.data || results.data.total === 0) return null
  const pages = Math.ceil(results.data.total / PAGE)

  return (
    <section aria-labelledby="questions-title" className="flex flex-col gap-3">
      <h2 id="questions-title" className="text-xl font-bold">
        Question by question
      </h2>
      <div className="overflow-x-auto bg-sheet">
        <table className="w-full text-left">
          <thead className="border-b border-rule text-sm text-graphite">
            <tr>
              <th scope="col" className="px-4 py-3 font-normal">Question</th>
              {keys.map((key) => (
                <th key={key} scope="col" className="px-4 py-3 text-right font-normal" title={metricName(key)}>
                  {key}
                </th>
              ))}
              <th scope="col" className="px-4 py-3 font-normal">Outcome</th>
            </tr>
          </thead>
          <tbody>
            {results.data.items.map((item) => (
              <tr key={item.question_id} className="border-b border-rule align-top last:border-b-0">
                <td className="max-w-md px-4 py-2.5">
                  <p>{item.question}</p>
                  <p className="text-sm text-graphite">
                    {item.question_id}
                    {item.answerable ? '' : ', not answered by the documents'}
                    {item.tags.length ? `, ${item.tags.join(', ')}` : ''}
                  </p>
                </td>
                {keys.map((key) => (
                  <td key={key} className="px-4 py-2.5 text-right">
                    {score(item.metrics[key])}
                  </td>
                ))}
                <td className="px-4 py-2.5 text-sm">
                  {item.error_message ? (
                    <span className="text-pencil">{item.error_message}</span>
                  ) : item.abstained === null ? (
                    <span className="text-graphite">Scored</span>
                  ) : item.abstained ? (
                    <span className={item.answerable ? 'text-pencil' : 'text-proof'}>Declined</span>
                  ) : (
                    <span className={item.answerable ? 'text-proof' : 'text-pencil'}>Answered</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <nav aria-label="Question pages" className="flex items-center gap-6">
          <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)} className="font-bold underline underline-offset-4 disabled:text-graphite/50 disabled:no-underline">
            Previous
          </button>
          <p className="text-graphite">
            Page {page + 1} of {pages}
          </p>
          <button type="button" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)} className="font-bold underline underline-offset-4 disabled:text-graphite/50 disabled:no-underline">
            Next
          </button>
        </nav>
      )}
    </section>
  )
}
