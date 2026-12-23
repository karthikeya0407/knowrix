import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'

import { compareRuns } from '../api/endpoints'
import { AdminOnly } from '../admin/AdminOnly'
import { VERDICT, metricName, score, signed, sortMetrics } from '../admin/metrics'
import { ErrorNote } from '../components/ui'

export function ComparePage() {
  return (
    <AdminOnly>
      <Comparison />
    </AdminOnly>
  )
}

function Comparison() {
  const [params] = useSearchParams()
  const baseline = params.get('baseline') ?? ''
  const candidate = params.get('candidate') ?? ''
  const comparison = useQuery({
    queryKey: ['evaluation', 'compare', baseline, candidate],
    queryFn: () => compareRuns(baseline, candidate),
    enabled: Boolean(baseline && candidate),
  })

  return (
    <article className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <Link to="/evaluation" className="self-start text-graphite underline underline-offset-4 hover:text-ink">
          All runs
        </Link>
        <h1 className="text-2xl font-bold">Comparing two runs</h1>
        {comparison.data && (
          <p className="max-w-[68ch] text-graphite">
            <Link to={`/evaluation/runs/${comparison.data.baseline.id}`} className="font-bold text-ink underline underline-offset-4">
              {comparison.data.baseline.label || 'Baseline'}
            </Link>{' '}
            against{' '}
            <Link to={`/evaluation/runs/${comparison.data.candidate.id}`} className="font-bold text-ink underline underline-offset-4">
              {comparison.data.candidate.label || 'Candidate'}
            </Link>
            , question by question. A change counts only when it is larger than chance would explain
            (95% interval of the difference).
          </p>
        )}
      </div>
      {comparison.isPending && <p role="status" className="text-graphite">Comparing…</p>}
      <ErrorNote error={comparison.error} />

      {comparison.data && (
        <>
          {comparison.data.warnings.length > 0 && (
            <ul className="flex flex-col gap-1 border-l-4 border-pencil pl-4">
              {comparison.data.warnings.map((warning, index) => (
                <li key={index}>{warning}</li>
              ))}
            </ul>
          )}
          <div className="overflow-x-auto bg-sheet">
            <table className="w-full text-left">
              <thead className="border-b border-rule text-sm text-graphite">
                <tr>
                  <th scope="col" className="px-4 py-3 font-normal">Measure</th>
                  <th scope="col" className="px-4 py-3 text-right font-normal">Before</th>
                  <th scope="col" className="px-4 py-3 text-right font-normal">After</th>
                  <th scope="col" className="px-4 py-3 text-right font-normal">Change (95% interval)</th>
                  <th scope="col" className="px-4 py-3 text-right font-normal">Questions better, same, worse</th>
                  <th scope="col" className="px-4 py-3 font-normal">Verdict</th>
                </tr>
              </thead>
              <tbody>
                {sortMetrics(comparison.data.metrics.map((m) => m.metric)).map((key) => {
                  const m = comparison.data.metrics.find((x) => x.metric === key)!
                  const verdict = VERDICT[m.verdict] ?? { label: m.verdict, tone: '' }
                  return (
                    <tr key={key} className="border-b border-rule last:border-b-0">
                      <th scope="row" className="px-4 py-2.5 text-left font-normal">
                        {metricName(key)} <span className="text-sm text-graphite">{key}</span>
                      </th>
                      <td className="px-4 py-2.5 text-right">{score(m.baseline)}</td>
                      <td className="px-4 py-2.5 text-right">{score(m.candidate)}</td>
                      <td className="px-4 py-2.5 text-right whitespace-nowrap">
                        {signed(m.difference)} <span className="text-sm text-graphite">({signed(m.ci_low)} to {signed(m.ci_high)})</span>
                      </td>
                      <td className="px-4 py-2.5 text-right text-graphite">
                        {m.better}, {m.same}, {m.worse}
                      </td>
                      <td className={`px-4 py-2.5 ${verdict.tone}`}>{verdict.label}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {Object.keys(comparison.data.changed_settings).length > 0 && (
            <section aria-labelledby="changed-title" className="flex flex-col gap-2">
              <h2 id="changed-title" className="text-lg font-bold">
                What differs between the runs
              </h2>
              <ul className="bg-sheet">
                {Object.entries(comparison.data.changed_settings).map(([name, change]) => (
                  <li key={name} className="border-b border-rule px-5 py-2.5 last:border-b-0">
                    <span className="font-bold">{name}</span>: <span className="text-graphite">{describe(change)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </article>
  )
}

function describe(change: unknown): string {
  const show = (value: unknown) => (value === null || value === undefined ? 'not set' : JSON.stringify(value))
  if (Array.isArray(change) && change.length === 2) return `${show(change[0])} before, ${show(change[1])} after`
  return show(change)
}
