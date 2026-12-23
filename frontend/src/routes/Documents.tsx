import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'

import { listDocuments, uploadDocument } from '../api/endpoints'
import type { Document, DocumentStatus } from '../api/endpoints'
import { Button, ErrorNote } from '../components/ui'

const ACCEPT = '.pdf,.docx,.txt,.md,.markdown,.html,.htm'
const PAGE = 50

const STATUS: Record<DocumentStatus, { label: string; tone: string }> = {
  uploaded: { label: 'Waiting', tone: 'text-graphite' },
  processing: { label: 'Reading…', tone: 'text-graphite' },
  ready: { label: 'Ready', tone: 'text-proof' },
  failed: { label: 'Could not be read', tone: 'text-pencil' },
}

const dates = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

export function Documents() {
  const queries = useQueryClient()
  const picker = useRef<HTMLInputElement>(null)
  const documents = useQuery({
    queryKey: ['documents'],
    queryFn: () => listDocuments(PAGE),
    // While something is being read, check again every two seconds.
    refetchInterval: (query) =>
      query.state.data?.items.some((d) => d.status === 'uploaded' || d.status === 'processing')
        ? 2000
        : false,
  })
  const upload = useMutation({
    mutationFn: uploadDocument,
    onSuccess: () => queries.invalidateQueries({ queryKey: ['documents'] }),
  })

  const items = documents.data?.items ?? []
  const total = documents.data?.total ?? 0

  return (
    <section aria-labelledby="documents-title" className="flex flex-col gap-6">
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
        <div>
          <input
            ref={picker}
            type="file"
            accept={ACCEPT}
            className="sr-only"
            aria-label="Choose a document to upload"
            tabIndex={-1}
            onChange={(event) => {
              const file = event.target.files?.[0]
              if (file) upload.mutate(file)
              event.target.value = ''
            }}
          />
          <Button onClick={() => picker.current?.click()} busy={upload.isPending}>
            {upload.isPending ? 'Uploading…' : 'Upload document'}
          </Button>
        </div>
      </div>

      <ErrorNote error={upload.error} />
      {upload.isSuccess && !upload.isPending && (
        <p role="status" className="text-proof">
          Uploaded {upload.data.original_filename}.
        </p>
      )}

      {documents.isPending && (
        <p role="status" className="text-graphite">
          Loading your documents…
        </p>
      )}
      <ErrorNote error={documents.error} />

      {documents.isSuccess && items.length === 0 && (
        <div className="border border-dashed border-graphite/50 px-6 py-10">
          <p className="text-lg font-bold">Upload your first document</p>
          <p className="mt-1 max-w-[60ch] text-graphite">
            PDF, Word, Markdown, HTML or plain text, up to 25 MB. Once Knowrix has read it, you can
            ask questions and every answer will show the passage it came from.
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
          {total > items.length && (
            <p className="border-t border-rule px-5 py-3 text-sm text-graphite">
              Showing the {items.length} most recent of {total}.
            </p>
          )}
        </div>
      )}
    </section>
  )
}

function DocumentRow({ document }: { document: Document }) {
  const status = STATUS[document.status]
  return (
    <tr className="border-b border-rule last:border-b-0">
      <td className="px-5 py-3">
        <p className="font-bold">{document.title}</p>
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
