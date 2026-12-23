import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'

import { getSystemStats, getWorkers, listJobs, retryJob } from '../api/endpoints'
import type { Job } from '../api/endpoints'
import { AdminOnly } from '../admin/AdminOnly'
import { Button, ErrorNote } from '../components/ui'
import { dateTimes } from '../documents/files'
import { STEPS } from '../documents/status'

const EVERY = 5000

export function Operations() {
  return (
    <AdminOnly>
      <OperationsPage />
    </AdminOnly>
  )
}

function OperationsPage() {
  const workers = useQuery({ queryKey: ['operations', 'workers'], queryFn: getWorkers, refetchInterval: EVERY })
  const dead = useQuery({ queryKey: ['operations', 'dead'], queryFn: () => listJobs({ deadLetters: true }), refetchInterval: EVERY })
  const stats = useQuery({ queryKey: ['operations', 'stats'], queryFn: getSystemStats, refetchInterval: EVERY })

  const w = workers.data
  const cache = stats.data?.cache
  const kinds = Object.entries((cache?.kinds ?? {}) as Record<string, { hits: number; misses: number; hit_rate: number }>)

  return (
    <div className="flex flex-col gap-10">
      <div>
        <h1 className="text-2xl font-bold">Operations</h1>
        <p className="max-w-[68ch] text-graphite">
          The background workers that read documents, the jobs that failed for good, and this
          server’s counters. Updates every few seconds.
        </p>
      </div>

      <section aria-labelledby="workers-title" className="flex flex-col gap-3">
        <h2 id="workers-title" className="text-xl font-bold">
          Workers
        </h2>
        <ErrorNote error={workers.error} />
        {w && (
          <>
            <p className="text-graphite">
              {w.backend === 'inline'
                ? 'Documents are processed inside the API server (no separate workers).'
                : w.workers.length === 0
                  ? 'No worker is answering. Uploaded documents wait until one starts.'
                  : `${w.workers.length} ${w.workers.length === 1 ? 'worker is' : 'workers are'} running.`}
              {w.error ? ` ${w.error}` : ''}
            </p>
            {w.workers.length > 0 && (
              <div className="overflow-x-auto bg-sheet">
                <table className="w-full text-left">
                  <thead className="border-b border-rule text-sm text-graphite">
                    <tr>
                      <th scope="col" className="px-4 py-3 font-normal">Worker</th>
                      <th scope="col" className="px-4 py-3 font-normal">Queues</th>
                      <th scope="col" className="px-4 py-3 text-right font-normal">Working on</th>
                      <th scope="col" className="px-4 py-3 text-right font-normal">Done since start</th>
                    </tr>
                  </thead>
                  <tbody>
                    {w.workers.map((worker) => (
                      <tr key={worker.name} className="border-b border-rule last:border-b-0">
                        <td className="px-4 py-2.5 break-all">{worker.name}</td>
                        <td className="px-4 py-2.5 text-graphite">{worker.queues.join(', ')}</td>
                        <td className="px-4 py-2.5 text-right">
                          {worker.active}
                          {worker.concurrency ? ` of ${worker.concurrency}` : ''}
                        </td>
                        <td className="px-4 py-2.5 text-right">{worker.processed}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {Object.entries(w.jobs).map(([type, states]) => (
              <Counts key={type} title={TYPE_NAMES[type] ?? type} values={states} />
            ))}
            <Counts title="Messages waiting in each queue" values={w.queues} />
          </>
        )}
      </section>

      <section aria-labelledby="dead-title" className="flex flex-col gap-3">
        <h2 id="dead-title" className="text-xl font-bold">
          Jobs that failed for good
        </h2>
        <p className="max-w-[68ch] text-sm text-graphite">
          After its last try a job stops here. Retry it once the cause is fixed (for example, the
          database or the model was unavailable).
        </p>
        <ErrorNote error={dead.error} />
        {dead.data && dead.data.items.length === 0 && <p className="text-proof">None.</p>}
        {dead.data && dead.data.items.length > 0 && (
          <ul className="bg-sheet">
            {dead.data.items.map((job) => (
              <DeadJob key={job.id} job={job} />
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="stats-title" className="flex flex-col gap-3">
        <h2 id="stats-title" className="text-xl font-bold">
          This server
        </h2>
        <ErrorNote error={stats.error} />
        {stats.data && (
          <dl className="grid max-w-3xl gap-x-10 gap-y-2 sm:grid-cols-[auto_1fr]">
            {cache && (
              <>
                <dt className="text-graphite">Cache</dt>
                <dd>
                  {cache.backend}
                  {kinds.length > 0
                    ? `: ${kinds.map(([kind, k]) => `${kind.replace(/_/g, ' ')} ${k.hits} hits, ${k.misses} misses`).join('; ')}`
                    : ', no lookups yet'}
                  {typeof cache.errors === 'number' && cache.errors > 0 ? `; ${cache.errors} errors` : ''}
                </dd>
              </>
            )}
            {stats.data.rate_limits && (
              <>
                <dt className="text-graphite">Rate limits</dt>
                <dd>
                  {stats.data.rate_limits.enabled
                    ? Object.entries(stats.data.rate_limits.rules)
                        .map(([group, rule]) => `${group} ${rule} (${stats.data.rate_limits?.rejected[group] ?? 0} refused)`)
                        .join(', ')
                    : 'off'}
                </dd>
              </>
            )}
            {stats.data.database_pool && (
              <>
                <dt className="text-graphite">Database connections</dt>
                <dd>
                  {stats.data.database_pool.checked_out} in use of {stats.data.database_pool.size} kept open (up to{' '}
                  {stats.data.database_pool.max_overflow} more under load)
                </dd>
              </>
            )}
          </dl>
        )}
      </section>
    </div>
  )
}

const TYPE_NAMES: Record<string, string> = {
  ingestion: 'Reading jobs',
  embedding: 'Preparing jobs',
  evaluation: 'Evaluation runs',
}

function Counts({ title, values }: { title: string; values: Record<string, unknown> }) {
  const entries = Object.entries(values ?? {}).filter(([, value]) => typeof value === 'number')
  if (entries.length === 0) return null
  return (
    <p className="text-graphite">
      {title}: {entries.map(([key, value]) => `${key} ${String(value)}`).join(', ')}
    </p>
  )
}

function DeadJob({ job }: { job: Job }) {
  const queries = useQueryClient()
  const retry = useMutation({
    mutationFn: () => retryJob(job.id),
    onSuccess: () => queries.invalidateQueries({ queryKey: ['operations'] }),
  })
  return (
    <li className="flex flex-wrap items-start justify-between gap-4 border-b border-rule px-5 py-3 last:border-b-0">
      <div className="min-w-0">
        <p>
          <span className="font-bold">{STEPS[job.job_type]}</span> for{' '}
          <Link to={`/documents/${job.document_id}`} className="underline underline-offset-4">
            the document
          </Link>{' '}
          (version {job.version_number}), {job.attempts} {job.attempts === 1 ? 'try' : 'tries'}
        </p>
        <p className="text-sm text-graphite">
          {job.error_message ?? job.error_code ?? 'No reason recorded'}
          {job.dead_lettered_at ? `, stopped ${dateTimes.format(new Date(job.dead_lettered_at))}` : ''}
        </p>
        <ErrorNote error={retry.error} />
      </div>
      {retry.isSuccess ? (
        <p role="status" className="text-proof">Sent again</p>
      ) : (
        <Button variant="quiet" busy={retry.isPending} onClick={() => retry.mutate()}>
          Retry
        </Button>
      )}
    </li>
  )
}
