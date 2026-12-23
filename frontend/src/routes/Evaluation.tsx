import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { createDataset, listDatasets, listRuns, startRun } from '../api/endpoints'
import type { DatasetCreate, Run, RunSummary } from '../api/endpoints'
import { AdminOnly } from '../admin/AdminOnly'
import { RUN_STATUS, metricName, score } from '../admin/metrics'
import { Button, ErrorNote } from '../components/ui'
import { dateTimes } from '../documents/files'

export function Evaluation() {
  return (
    <AdminOnly>
      <EvaluationPage />
    </AdminOnly>
  )
}

function EvaluationPage() {
  const navigate = useNavigate()
  const [chosen, setChosen] = useState<string[]>([])
  const datasets = useQuery({ queryKey: ['evaluation', 'datasets'], queryFn: listDatasets })
  const runs = useQuery({
    queryKey: ['evaluation', 'runs'],
    queryFn: () => listRuns(),
    refetchInterval: (query) =>
      query.state.data?.items.some((r) => r.status === 'queued' || r.status === 'running') ? 3000 : false,
  })

  function toggle(id: string) {
    setChosen((current) => (current.includes(id) ? current.filter((c) => c !== id) : [...current.slice(-1), id]))
  }

  const items = runs.data?.items ?? []
  const [older, newer] = [...chosen]
    .map((id) => items.find((r) => r.id === id))
    .filter((r): r is Run => Boolean(r))
    .sort((a, b) => a.created_at.localeCompare(b.created_at))

  return (
    <div className="flex flex-col gap-10">
      <div>
        <h1 className="text-2xl font-bold">Evaluation</h1>
        <p className="max-w-[68ch] text-graphite">
          Measure how well Knowrix finds evidence and answers, on question sets whose right answers
          are known, and compare runs to tell real improvements from noise.
        </p>
      </div>

      <section aria-labelledby="runs-title" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-4">
          <h2 id="runs-title" className="text-xl font-bold">
            Runs
          </h2>
          <Button
            disabled={!older || !newer}
            onClick={() => navigate(`/evaluation/compare?baseline=${older.id}&candidate=${newer.id}`)}
          >
            Compare the two chosen runs
          </Button>
        </div>
        <p className="text-sm text-graphite">Choose two finished runs on the same question set to compare them; the older one is the baseline.</p>
        <ErrorNote error={runs.error} />
        {runs.isSuccess && items.length === 0 && <p className="text-graphite">No runs yet. Start one below.</p>}
        {items.length > 0 && (
          <div className="overflow-x-auto bg-sheet">
            <table className="w-full text-left">
              <thead className="border-b border-rule text-sm text-graphite">
                <tr>
                  <th scope="col" className="px-4 py-3 font-normal"><span className="sr-only">Choose</span></th>
                  <th scope="col" className="px-4 py-3 font-normal">Run</th>
                  <th scope="col" className="px-4 py-3 font-normal">Question set</th>
                  <th scope="col" className="px-4 py-3 font-normal">Status</th>
                  <th scope="col" className="px-4 py-3 font-normal">Headline result</th>
                  <th scope="col" className="px-4 py-3 font-normal">Started</th>
                </tr>
              </thead>
              <tbody>
                {items.map((run) => (
                  <RunRow key={run.id} run={run} chosen={chosen.includes(run.id)} onToggle={() => toggle(run.id)} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <StartRun datasets={datasets.data?.items ?? []} />

      <section aria-labelledby="sets-title" className="flex flex-col gap-3">
        <h2 id="sets-title" className="text-xl font-bold">
          Question sets
        </h2>
        <ErrorNote error={datasets.error} />
        {datasets.data && datasets.data.items.length > 0 && (
          <ul className="bg-sheet">
            {datasets.data.items.map((set) => (
              <li key={set.id} className="flex flex-wrap items-baseline justify-between gap-x-6 border-b border-rule px-5 py-3 last:border-b-0">
                <span>
                  <span className="font-bold">{set.name}</span>{' '}
                  <span className="text-graphite">version {set.version}</span>
                </span>
                <span className="text-sm text-graphite">
                  {set.questions} questions, {set.unanswerable} without an answer in the documents
                </span>
              </li>
            ))}
          </ul>
        )}
        <AddDataset />
      </section>
    </div>
  )
}

function headline(run: Run): string {
  const summary = run.metrics as RunSummary
  const metrics = summary.metrics ?? {}
  const key = run.mode === 'answers' ? ['abstention_accuracy', 'context_recall'].find((k) => k in metrics) : ['recall@5', 'mrr'].find((k) => k in metrics)
  return key ? `${metricName(key)}: ${score(metrics[key].mean)}` : '—'
}

function RunRow({ run, chosen, onToggle }: { run: Run; chosen: boolean; onToggle: () => void }) {
  const status = RUN_STATUS[run.status] ?? { label: run.status, tone: '' }
  const active = run.status === 'queued' || run.status === 'running'
  return (
    <tr className="border-b border-rule last:border-b-0">
      <td className="px-4 py-3">
        <input
          type="checkbox"
          checked={chosen}
          onChange={onToggle}
          disabled={run.status !== 'succeeded'}
          aria-label={`Choose ${run.label || 'this run'} for comparison`}
          className="size-4 accent-ink"
        />
      </td>
      <td className="px-4 py-3">
        <Link to={`/evaluation/runs/${run.id}`} className="font-bold underline-offset-4 hover:underline">
          {run.label || (run.mode === 'answers' ? 'Answers' : 'Retrieval')}
        </Link>
        <p className="text-sm text-graphite">
          {run.mode === 'answers' ? 'Answers' : 'Retrieval only'}
          {run.simulated ? ', stand-in model' : ''}
        </p>
      </td>
      <td className="px-4 py-3 text-graphite">
        {run.dataset_name} v{run.dataset_version}
      </td>
      <td className={`px-4 py-3 ${status.tone}`}>
        {status.label}
        {active && run.questions > 0 ? ` (${run.questions_done} of ${run.questions})` : ''}
      </td>
      <td className="px-4 py-3">{run.status === 'succeeded' ? headline(run) : '—'}</td>
      <td className="px-4 py-3 whitespace-nowrap text-graphite">{dateTimes.format(new Date(run.created_at))}</td>
    </tr>
  )
}

const RETRIEVERS = [
  { id: 'rerank', label: 'Best match (what answers use)' },
  { id: 'hybrid', label: 'Meaning and words' },
  { id: 'dense', label: 'By meaning' },
  { id: 'sparse', label: 'Exact words' },
]

function StartRun({ datasets }: { datasets: { id: string; name: string; version: number; questions: number }[] }) {
  const queries = useQueryClient()
  const navigate = useNavigate()
  const [mode, setMode] = useState<'retrieval' | 'answers'>('retrieval')
  const start = useMutation({
    mutationFn: startRun,
    onSuccess: async (run) => {
      await queries.invalidateQueries({ queryKey: ['evaluation', 'runs'] })
      navigate(`/evaluation/runs/${run.id}`)
    },
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const cost = Number(form.get('max_cost'))
    start.mutate({
      dataset_id: String(form.get('dataset')),
      mode,
      retriever: mode === 'retrieval' ? (String(form.get('retriever')) as RunCreateRetriever) : null,
      label: String(form.get('label') ?? '').trim() || null,
      judge: mode === 'answers' && form.get('judge') === 'on',
      max_cost_usd: mode === 'answers' && cost > 0 ? cost : null,
      question_ids: null,
      settings: {},
    })
  }

  if (datasets.length === 0) return null
  return (
    <section aria-labelledby="start-title" className="flex flex-col gap-3">
      <h2 id="start-title" className="text-xl font-bold">
        Start a run
      </h2>
      <form onSubmit={submit} className="flex flex-col gap-4 bg-sheet px-5 py-5">
        <div className="flex flex-wrap gap-x-8 gap-y-4">
          <label className="flex flex-col gap-1">
            <span className="font-bold">Question set</span>
            <select name="dataset" className="rounded-control border border-rule bg-sheet px-3 py-2">
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} v{d.version} ({d.questions} questions)
                </option>
              ))}
            </select>
          </label>
          <fieldset className="flex flex-col gap-1">
            <legend className="mb-1 font-bold">Measure</legend>
            <div className="flex gap-4">
              <label className="flex items-center gap-1.5">
                <input type="radio" name="mode" checked={mode === 'retrieval'} onChange={() => setMode('retrieval')} className="size-4 accent-ink" />
                Finding evidence
              </label>
              <label className="flex items-center gap-1.5">
                <input type="radio" name="mode" checked={mode === 'answers'} onChange={() => setMode('answers')} className="size-4 accent-ink" />
                Answers
              </label>
            </div>
          </fieldset>
          {mode === 'retrieval' && (
            <label className="flex flex-col gap-1">
              <span className="font-bold">Search</span>
              <select name="retriever" className="rounded-control border border-rule bg-sheet px-3 py-2">
                {RETRIEVERS.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="flex flex-col gap-1">
            <span className="font-bold">Label</span>
            <input name="label" maxLength={200} placeholder="What this run tries" className="rounded-control border border-rule bg-sheet px-3 py-2" />
          </label>
        </div>
        {mode === 'answers' && (
          <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
            <label className="flex items-center gap-1.5">
              <input type="checkbox" name="judge" className="size-4 accent-ink" />
              Also grade the answers with a second model
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-bold">Spending limit for this run (US dollars)</span>
              <input name="max_cost" type="number" min="0.01" step="0.01" placeholder="Optional" className="w-40 rounded-control border border-rule bg-sheet px-3 py-2" />
            </label>
            <p className="max-w-[60ch] text-sm text-graphite">
              With the real model, answer runs cost money for every question; the run stops at the
              limit. Without an API key the stand-in model is used and costs nothing.
            </p>
          </div>
        )}
        <ErrorNote error={start.error} />
        <Button type="submit" className="self-start" busy={start.isPending}>
          Start run
        </Button>
      </form>
    </section>
  )
}

type RunCreateRetriever = 'dense' | 'sparse' | 'hybrid' | 'rerank'

function AddDataset() {
  const queries = useQueryClient()
  const picker = useRef<HTMLInputElement>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const add = useMutation({
    mutationFn: createDataset,
    onSuccess: () => queries.invalidateQueries({ queryKey: ['evaluation', 'datasets'] }),
  })

  async function read(file: File) {
    setProblem(null)
    add.reset()
    try {
      const parsed = JSON.parse(await file.text()) as Partial<DatasetCreate> & { questions?: unknown }
      if (!Array.isArray(parsed.questions)) {
        setProblem('The file needs a "questions" list (see evaluation/datasets in the repository for the format).')
        return
      }
      add.mutate({
        name: parsed.name || file.name.replace(/\.json$/i, ''),
        description: parsed.description ?? null,
        questions: parsed.questions as DatasetCreate['questions'],
      })
    } catch {
      setProblem('The file is not valid JSON.')
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <input
        ref={picker}
        type="file"
        accept=".json,application/json"
        className="sr-only"
        tabIndex={-1}
        aria-label="Choose a question set file"
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (file) void read(file)
        }}
      />
      <Button variant="quiet" className="self-start" busy={add.isPending} onClick={() => picker.current?.click()}>
        Add a question set from a JSON file
      </Button>
      {problem && <p className="text-pencil">{problem}</p>}
      {add.isError && <ErrorNote error={add.error instanceof ApiError ? add.error : new ApiError(0, 'error', String(add.error))} />}
      {add.isSuccess && (
        <p role="status" className="text-proof">
          Added “{add.data.name}”, version {add.data.version}, with {add.data.questions} questions.
        </p>
      )}
    </div>
  )
}
