import { useQuery } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import type { DragEvent } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'

import { listDocuments } from '../api/endpoints'
import type { Document } from '../api/endpoints'
import { Button, ErrorNote } from '../components/ui'
import { ACCEPT, dates } from '../documents/files'
import { STATUS, inProgress } from '../documents/status'
import { UploadList, useUploads } from '../documents/uploads'

const PAGE = 25

export function Documents() {
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const picker = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const { uploads, add, clearFinished } = useUploads()
  const deleted = (useLocation().state as { deleted?: string } | null)?.deleted

  const documents = useQuery({
    queryKey: ['documents', page],
    queryFn: () => listDocuments(PAGE, (page - 1) * PAGE),
    placeholderData: (previous) => previous,
    // While something is being read, check again every two seconds.
    refetchInterval: (query) =>
      query.state.data?.items.some((d) => inProgress(d.status)) ? 2000 : false,
  })

  const items = documents.data?.items ?? []
  const total = documents.data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE))

  function onDrop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    if (event.dataTransfer.files.length > 0) add(event.dataTransfer.files)
  }

  return (
    <section
      aria-labelledby="documents-title"
      className="relative flex flex-col gap-6"
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes('Files')) {
          event.preventDefault()
          setDragging(true)
        }
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false)
      }}
      onDrop={onDrop}
    >
      {dragging && (
        <div className="pointer-events-none absolute -inset-4 z-10 flex items-center justify-center border-2 border-dashed border-ink bg-paper/90">
          <p className="text-lg font-bold">Drop files to upload them</p>
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 id="documents-title" className="text-2xl font-bold">
            Documents
          </h1>
          {documents.isSuccess && total > 0 && (
            <p className="text-graphite">
              {total === 1 ? 'One document' : `${total} documents`} Knowrix can answer from
            </p>
          )}
        </div>
        <div className="flex items-center gap-4">
          <p className="hidden text-sm text-graphite sm:block">or drop files here</p>
          <input
            ref={picker}
            type="file"
            accept={ACCEPT}
            multiple
            className="sr-only"
            aria-label="Choose documents to upload"
            tabIndex={-1}
            onChange={(event) => {
              if (event.target.files) add(event.target.files)
              event.target.value = ''
            }}
          />
          <Button onClick={() => picker.current?.click()}>Upload documents</Button>
        </div>
      </div>

      {deleted && (
        <p role="status" className="text-graphite">
          Deleted “{deleted}”.
        </p>
      )}

      <UploadList uploads={uploads} onClear={clearFinished} />

      {documents.isPending && (
        <p role="status" className="text-graphite">
          Loading your documents…
        </p>
      )}
      <ErrorNote error={documents.error} />

      {documents.isSuccess && total === 0 && (
        <div className="border border-dashed border-graphite/50 px-6 py-10">
          <p className="text-lg font-bold">Upload your first document</p>
          <p className="mt-1 max-w-[60ch] text-graphite">
            PDF, Word, Markdown, HTML or plain text, up to 25 MB each. Drop them here or use the
            button. Once Knowrix has read a document, you can ask questions and every answer will
            show the passage it came from.
          </p>
        </div>
      )}

      {items.length > 0 && (
        <div className="overflow-x-auto bg-sheet">
          <table className="w-full text-left">
            <thead className="border-b border-rule text-sm text-graphite">
              <tr>
                <th scope="col" className="px-5 py-3 font-normal">Title</th>
                <th scope="col" className="px-5 py-3 font-normal">Status</th>
                <th scope="col" className="px-5 py-3 font-normal">Uploaded</th>
              </tr>
            </thead>
            <tbody>
              {items.map((document) => (
                <DocumentRow key={document.id} document={document} />
              ))}
            </tbody>
          </table>
        </div>
      )}

      {pages > 1 && (
        <nav aria-label="Pages" className="flex items-center gap-6">
          <PageLink page={page - 1} disabled={page <= 1} onGo={(p) => setParams({ page: String(p) })}>
            Newer
          </PageLink>
          <p className="text-graphite">
            Page {page} of {pages}
          </p>
          <PageLink page={page + 1} disabled={page >= pages} onGo={(p) => setParams({ page: String(p) })}>
            Older
          </PageLink>
        </nav>
      )}
    </section>
  )
}

function PageLink({ page, disabled, onGo, children }: { page: number; disabled: boolean; onGo: (page: number) => void; children: string }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={() => onGo(page)}
      className="font-bold underline underline-offset-4 disabled:cursor-not-allowed disabled:text-graphite/50 disabled:no-underline"
    >
      {children}
    </button>
  )
}

function DocumentRow({ document }: { document: Document }) {
  const status = STATUS[document.status]
  return (
    <tr className="border-b border-rule last:border-b-0 hover:bg-paper/60">
      <td className="px-5 py-3">
        <Link to={`/documents/${document.id}`} className="font-bold hover:underline hover:underline-offset-4">
          {document.title}
        </Link>
        {document.title !== document.original_filename && (
          <p className="text-sm text-graphite">{document.original_filename}</p>
        )}
      </td>
      <td className={`px-5 py-3 ${status.tone}`}>{status.label}</td>
      <td className="px-5 py-3 whitespace-nowrap text-graphite">
        {dates.format(new Date(document.created_at))}
      </td>
    </tr>
  )
}
