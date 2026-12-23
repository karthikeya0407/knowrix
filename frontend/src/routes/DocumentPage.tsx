import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import {
  deleteDocument,
  getChunks,
  getContent,
  getDocument,
  getProgress,
  processAgain,
  uploadVersion,
} from '../api/endpoints'
import type { DocumentBlock, DocumentDetail, DocumentProgress } from '../api/endpoints'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { Button, ErrorNote } from '../components/ui'
import { dates, dateTimes, fileProblem, formatBytes } from '../documents/files'
import { JOB_STATE, STATUS, STEPS, inProgress } from '../documents/status'

const TYPES: Record<string, string> = {
  'application/pdf': 'PDF',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'Word document',
  'text/plain': 'Plain text',
  'text/markdown': 'Markdown',
  'text/html': 'HTML',
}

export function DocumentPage() {
  const { documentId = '' } = useParams()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const [confirmDelete, setConfirmDelete] = useState(false)

  const document = useQuery({ queryKey: ['document', documentId], queryFn: () => getDocument(documentId) })
  const progress = useQuery({
    queryKey: ['document', documentId, 'progress'],
    queryFn: () => getProgress(documentId),
    refetchInterval: (query) => (query.state.data && inProgress(query.state.data.status) ? 2000 : false),
  })
  const status = progress.data?.status ?? document.data?.status

  // When reading finishes, the details, text and chunks change: fetch them again.
  const lastStatus = useRef(status)
  useEffect(() => {
    if (lastStatus.current && lastStatus.current !== status) {
      void queries.invalidateQueries({ queryKey: ['document', documentId] })
      void queries.invalidateQueries({ queryKey: ['documents'] })
    }
    lastStatus.current = status
  }, [status, documentId, queries])

  const remove = useMutation({
    mutationFn: () => deleteDocument(documentId),
    onSuccess: async () => {
      queries.removeQueries({ queryKey: ['document', documentId] })
      await queries.invalidateQueries({ queryKey: ['documents'] })
      navigate('/documents', { state: { deleted: document.data?.title } })
    },
  })

  if (document.isPending) {
    return (
      <p role="status" className="text-graphite">
        Loading the document…
      </p>
    )
  }
  if (document.isError) {
    const missing = document.error instanceof ApiError && document.error.status === 404
    return (
      <div className="flex flex-col gap-4">
        <BackLink />
        {missing ? (
          <>
            <h1 className="text-2xl font-bold">This document does not exist</h1>
            <p className="text-graphite">It may have been deleted.</p>
          </>
        ) : (
          <ErrorNote error={document.error} />
        )}
      </div>
    )
  }

  const detail = document.data
  const latest = detail.versions.reduce((a, b) => (b.version_number > a.version_number ? b : a), detail.versions[0])

  return (
    <article aria-labelledby="document-title" className="flex flex-col gap-8">
      <div className="flex flex-col gap-4">
        <BackLink />
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 id="document-title" className="text-2xl font-bold break-words">
              {detail.title}
            </h1>
            <p className="text-graphite">
              {detail.original_filename}, {TYPES[detail.content_type] ?? detail.content_type}
              {latest?.page_count ? `, ${latest.page_count} ${latest.page_count === 1 ? 'page' : 'pages'}` : ''}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <NewVersion detail={detail} />
            <Button variant="danger" onClick={() => setConfirmDelete(true)}>
              Delete document
            </Button>
          </div>
        </div>
      </div>

      {status && <Progress documentId={documentId} status={status} progress={progress.data} />}

      <Tabs
        label="Document"
        tabs={[
          { id: 'text', label: 'Text', content: <TextPanel documentId={documentId} ready={status === 'ready'} /> },
          { id: 'chunks', label: 'Search pieces', content: <ChunksPanel documentId={documentId} ready={status === 'ready'} /> },
          { id: 'versions', label: `Versions (${detail.versions.length})`, content: <VersionsPanel detail={detail} /> },
        ]}
      />

      <ConfirmDialog
        open={confirmDelete}
        title={`Delete “${detail.title}”?`}
        confirm="Delete document"
        cancel="Keep document"
        busy={remove.isPending}
        error={remove.error}
        onConfirm={() => remove.mutate()}
        onCancel={() => {
          setConfirmDelete(false)
          remove.reset()
        }}
      >
        <p>
          Its {detail.versions.length === 1 ? 'file' : `${detail.versions.length} versions`}, text
          and search index are removed, and Knowrix will no longer answer from it. Earlier answers
          that cited it will mark the source as deleted. This cannot be undone.
        </p>
      </ConfirmDialog>
    </article>
  )
}

function BackLink() {
  return (
    <Link to="/documents" className="self-start text-graphite underline underline-offset-4 hover:text-ink">
      All documents
    </Link>
  )
}

function Progress({ documentId, status, progress }: { documentId: string; status: DocumentProgress['status']; progress?: DocumentProgress }) {
  const queries = useQueryClient()
  const retry = useMutation({
    mutationFn: () => processAgain(documentId),
    onSuccess: (data) => queries.setQueryData(['document', documentId, 'progress'], data),
  })
  const label = STATUS[status]

  if (status === 'ready') {
    return (
      <p className="text-proof">
        <span className="font-bold">Ready.</span> Knowrix can answer questions from this document.{' '}
        <Link to={`/ask?document=${documentId}`} className="font-bold text-ink underline underline-offset-4">
          Ask about this document
        </Link>
      </p>
    )
  }

  // The newest run of each step.
  const steps = (['ingestion', 'embedding'] as const).map((type) => ({
    type,
    job: progress?.jobs.filter((j) => j.job_type === type).at(-1),
  }))
  const failedJob = progress?.jobs.find((j) => j.status === 'failed' && j.error_message)

  return (
    <section aria-label="Processing" className="flex flex-col gap-3 bg-sheet px-5 py-4" aria-live="polite">
      <p className={`font-bold ${label.tone}`}>{label.label}</p>
      <ol className="flex flex-col gap-1">
        {steps.map(({ type, job }) => (
          <li key={type} className="text-graphite">
            {STEPS[type]}: {job ? JOB_STATE[job.status] : 'waiting'}
            {job && job.attempts > 1 && job.status !== 'succeeded' ? ` (try ${job.attempts})` : ''}
          </li>
        ))}
      </ol>
      {status === 'failed' && (
        <>
          <p className="max-w-[68ch]">
            {progress?.processing_error ?? failedJob?.error_message ?? 'Knowrix could not read this document.'}
          </p>
          <ErrorNote error={retry.error} />
          <Button className="self-start" onClick={() => retry.mutate()} busy={retry.isPending}>
            Read it again
          </Button>
        </>
      )}
    </section>
  )
}

function NewVersion({ detail }: { detail: DocumentDetail }) {
  const queries = useQueryClient()
  const picker = useRef<HTMLInputElement>(null)
  const [percent, setPercent] = useState(0)
  const [problem, setProblem] = useState<string | null>(null)
  const send = useMutation({
    mutationFn: (file: File) => uploadVersion(detail.id, file, (f) => setPercent(Math.round(f * 100))),
    onSuccess: async (updated) => {
      queries.setQueryData(['document', detail.id], updated)
      await queries.invalidateQueries({ queryKey: ['document', detail.id] })
      await queries.invalidateQueries({ queryKey: ['documents'] })
    },
  })
  const newest = send.data?.versions.reduce((a, b) => Math.max(a, b.version_number), 0)

  return (
    <div className="flex flex-col items-end gap-1">
      <input
        ref={picker}
        type="file"
        className="sr-only"
        tabIndex={-1}
        aria-label="Choose the new version’s file"
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (!file) return
          const found = fileProblem(file)
          setProblem(found)
          if (!found) {
            setPercent(0)
            send.mutate(file)
          }
        }}
      />
      <Button variant="primary" onClick={() => picker.current?.click()} busy={send.isPending}>
        {send.isPending ? `Uploading ${percent}%` : 'Upload new version'}
      </Button>
      {problem && <p className="text-sm text-pencil">{problem}</p>}
      {send.isError && <p className="max-w-xs text-right text-sm text-pencil">{(send.error as Error).message}</p>}
      {send.isSuccess && (
        <p role="status" className="text-sm text-proof">
          Version {newest} uploaded. Knowrix is reading it.
        </p>
      )}
    </div>
  )
}

type Tab = { id: string; label: string; content: ReactNode }

/** Accessible tabs: arrow keys move between them, only the chosen panel is shown. */
function Tabs({ label, tabs }: { label: string; tabs: Tab[] }) {
  const [current, setCurrent] = useState(tabs[0].id)
  const refs = useRef<Record<string, HTMLButtonElement | null>>({})

  function onKey(event: KeyboardEvent, index: number) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step) return
    event.preventDefault()
    const next = tabs[(index + step + tabs.length) % tabs.length]
    setCurrent(next.id)
    refs.current[next.id]?.focus()
  }

  return (
    <div className="flex flex-col gap-5">
      <div role="tablist" aria-label={label} className="flex gap-6 border-b border-rule">
        {tabs.map((tab, index) => (
          <button
            key={tab.id}
            ref={(element) => {
              refs.current[tab.id] = element
            }}
            role="tab"
            id={`tab-${tab.id}`}
            aria-controls={`panel-${tab.id}`}
            aria-selected={current === tab.id}
            tabIndex={current === tab.id ? 0 : -1}
            onClick={() => setCurrent(tab.id)}
            onKeyDown={(event) => onKey(event, index)}
            className={`-mb-px border-b-2 pb-2 ${current === tab.id ? 'border-ink font-bold text-ink' : 'border-transparent text-graphite hover:text-ink'}`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {tabs.map((tab) => (
        <div key={tab.id} role="tabpanel" id={`panel-${tab.id}`} aria-labelledby={`tab-${tab.id}`} hidden={current !== tab.id}>
          {current === tab.id && tab.content}
        </div>
      ))}
    </div>
  )
}

const TEXT_PAGE = 100

function TextPanel({ documentId, ready }: { documentId: string; ready: boolean }) {
  const content = useInfiniteQuery({
    queryKey: ['document', documentId, 'content'],
    queryFn: ({ pageParam }) => getContent(documentId, TEXT_PAGE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.blocks.length < last.total ? last.offset + last.blocks.length : undefined),
    enabled: ready,
  })
  if (!ready) return <NotYet>The text appears here once Knowrix has read the document.</NotYet>
  if (content.isPending) return <p className="text-graphite">Loading the text…</p>
  if (content.isError) return <ErrorNote error={content.error} />
  const blocks = content.data.pages.flatMap((page) => page.blocks)
  const total = content.data.pages[0]?.total ?? 0
  if (blocks.length === 0) return <NotYet>No text was found in this document.</NotYet>

  return (
    <div className="flex flex-col gap-4 bg-sheet px-6 py-6 sm:px-10">
      <p className="text-sm text-graphite">
        The text as Knowrix read it from version {content.data.pages[0].version_number}. Answers quote these passages.
      </p>
      <div className="flex flex-col gap-3">
        {blocks.map((block, index) => (
          <Block key={block.block_index} block={block} newPage={block.page_number !== null && block.page_number !== blocks[index - 1]?.page_number} />
        ))}
      </div>
      {content.hasNextPage && (
        <Button variant="quiet" className="self-start" busy={content.isFetchingNextPage} onClick={() => content.fetchNextPage()}>
          Show more ({total - blocks.length} more passages)
        </Button>
      )}
    </div>
  )
}

function Block({ block, newPage }: { block: DocumentBlock; newPage: boolean }) {
  return (
    <>
      {newPage && <p className="mt-2 text-sm text-graphite">Page {block.page_number}</p>}
      {block.kind === 'heading' ? (
        <h3 className="mt-3 text-lg font-bold">{block.text}</h3>
      ) : (
        <p className={`passage ${block.kind === 'table' ? 'whitespace-pre-wrap' : ''}`}>{block.text}</p>
      )}
    </>
  )
}

const CHUNK_PAGE = 20

function ChunksPanel({ documentId, ready }: { documentId: string; ready: boolean }) {
  const chunks = useInfiniteQuery({
    queryKey: ['document', documentId, 'chunks'],
    queryFn: ({ pageParam }) => getChunks(documentId, CHUNK_PAGE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.offset + last.chunks.length < last.total ? last.offset + last.chunks.length : undefined),
    enabled: ready,
  })
  if (!ready) return <NotYet>The search pieces appear here once Knowrix has read the document.</NotYet>
  if (chunks.isPending) return <p className="text-graphite">Loading the search pieces…</p>
  if (chunks.isError) return <ErrorNote error={chunks.error} />
  const items = chunks.data.pages.flatMap((page) => page.chunks)
  const total = chunks.data.pages[0]?.total ?? 0

  return (
    <div className="flex flex-col gap-4">
      <p className="max-w-[68ch] text-graphite">
        Knowrix splits the text into {total} {total === 1 ? 'piece' : 'pieces'} and searches them
        when you ask a question; an answer cites the pieces it used.
      </p>
      <ol className="flex flex-col gap-3">
        {items.map((chunk) => (
          <li key={chunk.chunk_index} className="bg-sheet px-6 py-4">
            <p className="text-sm text-graphite">
              Piece {chunk.chunk_index + 1}
              {chunk.page_number !== null ? `, page ${chunk.page_number}` : ''}, about{' '}
              {Math.max(1, Math.round(chunk.token_count * 0.75))} words
            </p>
            <div className="mt-1 flex flex-col gap-2">
              {paragraphs(chunk.content).map((paragraph, index) => (
                <p key={index} className="passage">
                  {paragraph}
                </p>
              ))}
            </div>
          </li>
        ))}
      </ol>
      {chunks.hasNextPage && (
        <Button variant="quiet" className="self-start" busy={chunks.isFetchingNextPage} onClick={() => chunks.fetchNextPage()}>
          Show more ({total - items.length} more pieces)
        </Button>
      )}
    </div>
  )
}

function VersionsPanel({ detail }: { detail: DocumentDetail }) {
  const versions = [...detail.versions].sort((a, b) => b.version_number - a.version_number)
  return (
    <div className="overflow-x-auto bg-sheet">
      <table className="w-full text-left">
        <thead className="border-b border-rule text-sm text-graphite">
          <tr>
            <th scope="col" className="px-5 py-3 font-normal">Version</th>
            <th scope="col" className="px-5 py-3 font-normal">Uploaded</th>
            <th scope="col" className="px-5 py-3 font-normal">Size</th>
            <th scope="col" className="px-5 py-3 font-normal">Pages</th>
          </tr>
        </thead>
        <tbody>
          {versions.map((version, index) => (
            <tr key={version.id} className="border-b border-rule last:border-b-0">
              <td className="px-5 py-3">
                <span className="font-bold">Version {version.version_number}</span>
                {index === 0 && <span className="ml-2 text-proof">answers use this one</span>}
              </td>
              <td className="px-5 py-3 whitespace-nowrap text-graphite" title={dateTimes.format(new Date(version.created_at))}>
                {dates.format(new Date(version.created_at))}
              </td>
              <td className="px-5 py-3 text-graphite">{formatBytes(version.file_size_bytes)}</td>
              <td className="px-5 py-3 text-graphite">{version.page_count ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Source line breaks inside a paragraph are wrapping, not meaning: keep blank-line breaks. */
function paragraphs(text: string): string[] {
  return text
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.replace(/\s*\n\s*/g, ' ').trim())
    .filter(Boolean)
}

function NotYet({ children }: { children: ReactNode }) {
  return <p className="border border-dashed border-graphite/50 px-6 py-8 text-graphite">{children}</p>
}
