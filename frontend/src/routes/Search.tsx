import { useQueries, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'

import { listDocuments, search } from '../api/endpoints'
import type { SearchMode, SearchResponse, SearchResult } from '../api/endpoints'
import { Button, ErrorNote } from '../components/ui'

/** The four ways to search, named for what they do for the person. */
export const MODES: { id: SearchMode; label: string; help: string }[] = [
  { id: 'best', label: 'Best match', help: 'Meaning and words combined, then re-read by a second model. Answers use this.' },
  { id: 'meaning', label: 'By meaning', help: 'Finds passages that say the same thing in other words.' },
  { id: 'words', label: 'Exact words', help: 'Finds passages that contain your words.' },
  { id: 'combined', label: 'Meaning and words', help: 'Both lists merged into one.' },
]

const TYPES = [
  { id: 'application/pdf', label: 'PDF' },
  { id: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', label: 'Word' },
  { id: 'text/markdown', label: 'Markdown' },
  { id: 'text/html', label: 'HTML' },
  { id: 'text/plain', label: 'Plain text' },
]

const SOURCE_NAMES: Record<string, string> = {
  dense: 'by meaning',
  sparse: 'exact words',
  hybrid: 'combined',
  rerank: 'best match',
}

export function Search() {
  const [params, setParams] = useSearchParams()
  const query = params.get('q') ?? ''
  const view = params.get('view') === 'compare' ? 'compare' : 'single'
  const mode = (MODES.find((m) => m.id === params.get('mode'))?.id ?? 'best') as SearchMode
  const types = params.getAll('type')
  const documentId = params.get('document') ?? ''
  const topK = Number(params.get('top')) || 10
  const filters = { contentTypes: types, documentId: documentId || undefined }

  const documents = useQuery({ queryKey: ['documents', 'all'], queryFn: () => listDocuments(100, 0) })

  function update(change: Record<string, string | string[] | null>) {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(change)) {
      next.delete(key)
      if (Array.isArray(value)) value.forEach((v) => next.append(key, v))
      else if (value) next.set(key, value)
    }
    setParams(next)
  }

  return (
    <section aria-labelledby="search-title" className="flex flex-col gap-6">
      <div>
        <h1 id="search-title" className="text-2xl font-bold">
          Search
        </h1>
        <p className="max-w-[68ch] text-graphite">
          Find passages in your documents without asking for an answer, and see how each way of
          searching ranks them.
        </p>
      </div>

      <SearchForm initial={query} onSearch={(q) => update({ q })} />

      <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 font-bold">Show</legend>
          <div className="flex gap-4">
            <Choice name="view" checked={view === 'single'} onChange={() => update({ view: null })}>
              One way
            </Choice>
            <Choice name="view" checked={view === 'compare'} onChange={() => update({ view: 'compare' })}>
              All four side by side
            </Choice>
          </div>
        </fieldset>

        {view === 'single' && (
          <label className="flex flex-col gap-1">
            <span className="font-bold">Search</span>
            <select
              value={mode}
              onChange={(event) => update({ mode: event.target.value === 'best' ? null : event.target.value })}
              className="rounded-control border border-rule bg-sheet px-3 py-2"
            >
              {MODES.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>
        )}

        <label className="flex flex-col gap-1">
          <span className="font-bold">Document</span>
          <select
            value={documentId}
            onChange={(event) => update({ document: event.target.value || null })}
            className="max-w-xs rounded-control border border-rule bg-sheet px-3 py-2"
          >
            <option value="">All documents</option>
            {documents.data?.items.map((d) => (
              <option key={d.id} value={d.id}>
                {d.title}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1">
          <span className="font-bold">Results</span>
          <select
            value={topK}
            onChange={(event) => update({ top: event.target.value === '10' ? null : event.target.value })}
            className="rounded-control border border-rule bg-sheet px-3 py-2"
          >
            {[5, 10, 20].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>

        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 font-bold">File types</legend>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {TYPES.map((type) => (
              <label key={type.id} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={types.includes(type.id)}
                  onChange={(event) =>
                    update({ type: event.target.checked ? [...types, type.id] : types.filter((t) => t !== type.id) })
                  }
                  className="size-4 accent-ink"
                />
                {type.label}
              </label>
            ))}
          </div>
        </fieldset>
      </div>

      {view === 'single' && <p className="-mt-2 text-sm text-graphite">{MODES.find((m) => m.id === mode)?.help}</p>}

      {query &&
        (view === 'single' ? (
          <Single mode={mode} query={query} topK={topK} filters={filters} />
        ) : (
          <Compare query={query} topK={topK} filters={filters} />
        ))}
    </section>
  )
}

function SearchForm({ initial, onSearch }: { initial: string; onSearch: (query: string) => void }) {
  const [value, setValue] = useState(initial)
  const [seen, setSeen] = useState(initial)
  // Follow the address (back and forward buttons) without overwriting typing.
  if (initial !== seen) {
    setSeen(initial)
    setValue(initial)
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    if (value.trim()) onSearch(value.trim())
  }
  return (
    <form role="search" onSubmit={submit} className="flex max-w-3xl gap-3">
      <label htmlFor="search-query" className="sr-only">
        Words or a question to search for
      </label>
      <input
        id="search-query"
        type="search"
        value={value}
        maxLength={1000}
        onChange={(event) => setValue(event.target.value)}
        placeholder="Words or a question to search for"
        className="min-w-0 flex-1 rounded-control border border-rule bg-sheet px-4 py-2 text-lg placeholder:text-graphite/70 focus-visible:border-ink"
      />
      <Button type="submit" disabled={!value.trim()}>
        Search
      </Button>
    </form>
  )
}

function Choice({ name, checked, onChange, children }: { name: string; checked: boolean; onChange: () => void; children: ReactNode }) {
  return (
    <label className="flex items-center gap-1.5">
      <input type="radio" name={name} checked={checked} onChange={onChange} className="size-4 accent-ink" />
      {children}
    </label>
  )
}

type Props = { query: string; topK: number; filters: { contentTypes: string[]; documentId?: string } }

function Single({ mode, query, topK, filters }: Props & { mode: SearchMode }) {
  const result = useQuery({
    queryKey: ['search', mode, query, topK, filters],
    queryFn: ({ signal }) => search(mode, query, topK, filters, signal),
  })
  if (result.isPending) return <p role="status" className="text-graphite">Searching…</p>
  if (result.isError) return <ErrorNote error={result.error} />
  return (
    <div className="flex flex-col gap-3">
      <Summary response={result.data} />
      {result.data.results.length === 0 ? (
        <Nothing />
      ) : (
        <ol className="flex flex-col gap-3">
          {result.data.results.map((item) => (
            <li key={item.chunk_id}>
              <ResultCard item={item} query={query} showSources />
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function Compare({ query, topK, filters }: Props) {
  const [active, setActive] = useState<string | null>(null)
  const results = useQueries({
    queries: MODES.map((m) => ({
      queryKey: ['search', m.id, query, topK, filters],
      queryFn: ({ signal }: { signal: AbortSignal }) => search(m.id, query, topK, filters, signal),
    })),
  })
  return (
    <div className="flex flex-col gap-3">
      <p className="max-w-[68ch] text-sm text-graphite">
        Point at a passage to see where the other ways placed it. Scores only compare results within
        one column.
      </p>
      <div className="grid gap-6 md:grid-cols-2 2xl:grid-cols-4">
        {MODES.map((m, index) => {
          const result = results[index]
          return (
            <section key={m.id} aria-label={m.label} className="flex min-w-0 flex-col gap-3">
              <div>
                <h2 className="text-lg font-bold">{m.label}</h2>
                {result.data && <Summary response={result.data} compact />}
              </div>
              {result.isPending && <p className="text-graphite">Searching…</p>}
              {result.isError && <ErrorNote error={result.error} />}
              {result.data && result.data.results.length === 0 && <Nothing />}
              {result.data && result.data.results.length > 0 && (
                <ol className="flex flex-col gap-2">
                  {result.data.results.map((item) => (
                    <li
                      key={item.chunk_id}
                      onMouseEnter={() => setActive(item.chunk_id)}
                      onMouseLeave={() => setActive(null)}
                      onFocus={() => setActive(item.chunk_id)}
                    >
                      <ResultCard item={item} query={query} compact active={active === item.chunk_id} />
                    </li>
                  ))}
                </ol>
              )}
            </section>
          )
        })}
      </div>
    </div>
  )
}

function Summary({ response, compact = false }: { response: SearchResponse; compact?: boolean }) {
  const total = Object.values(response.timings_ms ?? {}).reduce((sum, value) => sum + (typeof value === 'number' ? value : 0), 0)
  const ms = typeof response.timings_ms?.total === 'number' ? response.timings_ms.total : total
  const count = response.results.length
  return (
    <p className="text-sm text-graphite">
      {count === 1 ? 'One passage' : `${count} passages`}
      {ms > 0 ? ` in ${Math.round(ms)} ms` : ''}
      {response.cached && !compact ? ' (repeated search, from the cache)' : ''}
    </p>
  )
}

function Nothing() {
  return (
    <p className="border border-dashed border-graphite/50 px-5 py-4 text-graphite">
      No passage matches. Try other words, fewer filters, or another way of searching.
    </p>
  )
}

function ResultCard({ item, query, compact = false, active = false, showSources = false }: { item: SearchResult; query: string; compact?: boolean; active?: boolean; showSources?: boolean }) {
  const where = [item.document_title, item.page_number !== null ? `page ${item.page_number}` : null].filter(Boolean).join(', ')
  const placed = showSources && item.sources ? Object.entries(item.sources) : []
  return (
    <article className={`bg-sheet px-5 py-4 ${active ? 'outline-2 outline-ink' : ''}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="text-sm text-graphite">
          <span className="font-bold text-ink">{item.rank}</span>{' '}
          <Link to={`/documents/${item.document_id}`} className="underline-offset-4 hover:underline">
            {where}
          </Link>
        </p>
        <p className="text-sm text-graphite" title="Scores compare results within one search, not across searches.">
          score {item.score.toFixed(compact ? 2 : 3)}
        </p>
      </div>
      <p className={`passage mt-1 ${compact ? 'line-clamp-5 text-base' : ''}`}>{marked(item.content, query)}</p>
      {placed.length > 0 && (
        <p className="mt-2 text-sm text-graphite">
          Placed{' '}
          {placed.map(([name, source], index) => (
            <span key={name}>
              {index > 0 ? ', ' : ''}
              {source.rank}
              {ordinal(source.rank)} {SOURCE_NAMES[name] ?? name}
            </span>
          ))}
        </p>
      )}
    </article>
  )
}

function ordinal(n: number): string {
  const tens = n % 100
  if (tens >= 11 && tens <= 13) return 'th'
  return ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] ?? 'th'
}

const STOP = new Set(['the', 'and', 'for', 'are', 'was', 'what', 'who', 'how', 'does', 'with', 'from', 'that', 'this', 'have', 'can', 'our', 'you', 'your'])

/** The searched words highlighted where they occur (whole words, any case). */
export function marked(text: string, query: string): ReactNode {
  const words = [...new Set(query.toLowerCase().match(/[\p{L}\p{N}]{3,}/gu) ?? [])].filter((w) => !STOP.has(w))
  if (words.length === 0) return text
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(${words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?![\\p{L}\\p{N}])`, 'giu')
  const parts = text.split(pattern)
  return parts.map((part, index) => (index % 2 === 1 ? <mark key={index}>{part}</mark> : part))
}
