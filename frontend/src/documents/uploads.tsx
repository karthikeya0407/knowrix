import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useRef, useState } from 'react'
import { Link } from 'react-router'

import { ApiError } from '../api/client'
import { uploadDocument } from '../api/endpoints'
import { fileProblem, formatBytes } from './files'

export type Upload = {
  key: string
  file: File
  state: 'waiting' | 'sending' | 'done' | 'failed'
  progress: number
  documentId?: string
  error?: string
}

/** Uploads files one after another (one connection at a time keeps progress honest and the
 * server's per-user rate limit happy) and remembers each one's outcome. */
export function useUploads() {
  const queries = useQueryClient()
  const [uploads, setUploads] = useState<Upload[]>([])
  const queue = useRef<Upload[]>([])
  const running = useRef(false)

  const update = useCallback((key: string, change: Partial<Upload>) => {
    setUploads((all) => all.map((u) => (u.key === key ? { ...u, ...change } : u)))
  }, [])

  const drain = useCallback(async () => {
    if (running.current) return
    running.current = true
    while (queue.current.length > 0) {
      const next = queue.current.shift()!
      update(next.key, { state: 'sending' })
      try {
        const document = await uploadDocument(next.file, (progress) => update(next.key, { progress }))
        update(next.key, { state: 'done', progress: 1, documentId: document.id })
        await queries.invalidateQueries({ queryKey: ['documents'] })
      } catch (error) {
        update(next.key, {
          state: 'failed',
          error: error instanceof ApiError ? error.message : 'The upload failed. Try again.',
        })
      }
    }
    running.current = false
  }, [queries, update])

  const add = useCallback(
    (files: FileList | File[]) => {
      const added: Upload[] = []
      for (const file of Array.from(files)) {
        const problem = fileProblem(file)
        const upload: Upload = {
          key: `${file.name}-${file.size}-${crypto.randomUUID()}`,
          file,
          state: problem ? 'failed' : 'waiting',
          progress: 0,
          error: problem ?? undefined,
        }
        added.push(upload)
        if (!problem) queue.current.push(upload)
      }
      setUploads((all) => [...added, ...all])
      void drain()
    },
    [drain],
  )

  const clearFinished = useCallback(() => {
    setUploads((all) => all.filter((u) => u.state === 'waiting' || u.state === 'sending'))
  }, [])

  return { uploads, add, clearFinished }
}

export function UploadList({ uploads, onClear }: { uploads: Upload[]; onClear: () => void }) {
  if (uploads.length === 0) return null
  const finished = uploads.filter((u) => u.state === 'done' || u.state === 'failed').length
  return (
    <section aria-label="Uploads" className="bg-sheet">
      <ul>
        {uploads.map((upload) => (
          <li key={upload.key} className="border-b border-rule px-5 py-3 last:border-b-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4">
              <p className="font-bold break-all">{upload.file.name}</p>
              <p className="text-sm text-graphite">{formatBytes(upload.file.size)}</p>
            </div>
            <UploadState upload={upload} />
          </li>
        ))}
      </ul>
      {finished > 0 && (
        <div className="border-t border-rule px-5 py-2">
          <button type="button" onClick={onClear} className="text-sm text-graphite underline underline-offset-4 hover:text-ink">
            Clear finished uploads
          </button>
        </div>
      )}
    </section>
  )
}

function UploadState({ upload }: { upload: Upload }) {
  if (upload.state === 'failed') {
    return <p className="mt-1 text-pencil">{upload.error}</p>
  }
  if (upload.state === 'done') {
    return (
      <p className="mt-1 text-proof">
        Uploaded.{' '}
        <Link to={`/documents/${upload.documentId}`} className="font-bold underline underline-offset-4">
          Open document
        </Link>
      </p>
    )
  }
  const percent = Math.round(upload.progress * 100)
  return (
    <div className="mt-2 flex items-center gap-3">
      <progress
        max={100}
        value={upload.state === 'waiting' ? 0 : percent}
        aria-label={`Uploading ${upload.file.name}`}
        className="h-1.5 flex-1 appearance-none overflow-hidden bg-rule [&::-moz-progress-bar]:bg-ink [&::-webkit-progress-bar]:bg-rule [&::-webkit-progress-value]:bg-ink"
      />
      <span className="w-20 text-right text-sm text-graphite">
        {upload.state === 'waiting' ? 'Waiting' : `${percent}%`}
      </span>
    </div>
  )
}
