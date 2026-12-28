import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { listConversations, listDocuments } from '../api/endpoints'
import { Topics, useTopics } from '../ask/topics'
import { useSession } from '../auth/session'
import { ArrowIcon, AskIcon, DocumentIcon, PlusIcon } from '../components/icons'
import { Button, ErrorNote } from '../components/ui'
import type { DocumentStatus } from '../api/endpoints'
import { dates, kindOf } from '../documents/files'
import { inProgress, STATUS } from '../documents/status'

/** The signed-in home page: ask straight away, pick up a conversation, see your documents. */
export function Home() {
  const { session } = useSession()
  const navigate = useNavigate()
  const [question, setQuestion] = useState('')
  const conversations = useQuery({ queryKey: ['conversations'], queryFn: () => listConversations() })
  const documents = useQuery({
    queryKey: ['documents', 'all'],
    queryFn: () => listDocuments(100, 0),
    refetchInterval: (query) => (query.state.data?.items.some((d) => inProgress(d.status)) ? 3000 : false),
  })
  const topics = useTopics()

  const items = documents.data?.items ?? []
  const ready = items.filter((d) => d.status === 'ready').length
  const reading = items.filter((d) => inProgress(d.status)).length
  const failed = items.filter((d) => d.status === 'failed')
  const recent = (conversations.data?.items ?? []).slice(0, 5)
  const name = session.status === 'signed-in' ? session.user.full_name?.split(' ')[0] : undefined
  const noDocuments = documents.isSuccess && items.length === 0

  function askNow(text: string) {
    const trimmed = text.trim()
    if (trimmed) navigate('/ask', { state: { question: trimmed } })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    askNow(question)
  }

  return (
    <div className="flex flex-col gap-10">
      <section
        aria-labelledby="home-title"
        className="flex flex-col gap-5 rounded-lg border border-rule bg-sheet px-6 py-7 md:px-8 md:py-9"
      >
        <div className="flex flex-col gap-1">
          <h1 id="home-title" className="text-2xl font-bold">
            {name ? `What would you like to know, ${name}?` : 'What would you like to know?'}
          </h1>
          <p className="text-graphite">
            {noDocuments
              ? 'Knowrix answers only from your documents, with the source beside every statement.'
              : 'Ask in your own words. Every answer shows the passages it came from.'}
          </p>
        </div>
        {noDocuments ? (
          <div className="flex flex-col items-start gap-3 rounded-lg border-2 border-dashed border-rule px-6 py-8">
            <p className="text-lg font-bold">Start by adding a document</p>
            <p className="max-w-[56ch] text-graphite">PDF, Word, Markdown, HTML or plain text, up to 25 MB each. Knowrix reads each page and section so it can quote them back to you.</p>
            <Link
              to="/documents"
              className="mt-1 inline-flex items-center gap-2 rounded-control bg-ink px-4 py-2 font-bold text-paper hover:bg-ink/90"
            >
              <PlusIcon />
              Upload your first document
            </Link>
          </div>
        ) : (
          <>
            <form onSubmit={submit} className="flex flex-col gap-3 sm:flex-row">
              <label htmlFor="home-question" className="sr-only">
                Your question
              </label>
              <input
                id="home-question"
                value={question}
                maxLength={2000}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="Ask a question about your documents"
                className="min-w-0 flex-1 rounded-control border border-rule bg-paper/50 px-4 py-3 text-lg placeholder:text-graphite/70 focus-visible:border-ink focus-visible:bg-sheet"
              />
              <Button type="submit" disabled={!question.trim()} className="gap-2 px-5 py-3">
                Ask
                <ArrowIcon />
              </Button>
            </form>
            <Topics topics={topics.data ?? []} onPick={askNow} />
          </>
        )}
      </section>

      <div className="grid gap-10 lg:grid-cols-2">
        <section aria-labelledby="recent-title" className="flex flex-col gap-3">
          <div className="flex items-baseline justify-between gap-4">
            <h2 id="recent-title" className="text-lg font-bold">
              Recent conversations
            </h2>
            {recent.length > 0 && (
              <Link to="/ask" className="text-sm text-graphite underline underline-offset-4 hover:text-ink">
                New conversation
              </Link>
            )}
          </div>
          <ErrorNote error={conversations.error} />
          {conversations.isSuccess && recent.length === 0 && (
            <p className="rounded-lg border border-dashed border-rule px-5 py-6 text-graphite">
              Your questions and their answers will be kept here.
            </p>
          )}
          {recent.length > 0 && (
            <ul className="overflow-hidden rounded-lg border border-rule bg-sheet">
              {recent.map((conversation) => (
                <li key={conversation.id} className="border-b border-rule last:border-b-0">
                  <Link
                    to={`/ask/${conversation.id}`}
                    className="flex items-center gap-3 px-5 py-3.5 transition-colors hover:bg-paper/70"
                  >
                    <AskIcon className="shrink-0 text-graphite" />
                    <span className="line-clamp-1 flex-1 font-bold">{conversation.title || 'Untitled conversation'}</span>
                    <span className="shrink-0 text-sm text-graphite">{dates.format(new Date(conversation.updated_at))}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-labelledby="library-title" className="flex flex-col gap-3">
          <div className="flex items-baseline justify-between gap-4">
            <h2 id="library-title" className="text-lg font-bold">
              Your documents
            </h2>
            <Link to="/documents" className="text-sm text-graphite underline underline-offset-4 hover:text-ink">
              Manage documents
            </Link>
          </div>
          <ErrorNote error={documents.error} />
          {documents.isSuccess && items.length > 0 && (
            <div className="overflow-hidden rounded-lg border border-rule bg-sheet">
              <p className="border-b border-rule px-5 py-3">
                <span className="font-bold text-proof">{ready}</span>{' '}
                {ready === 1 ? 'document is' : 'documents are'} ready for questions
                {reading > 0 && (
                  <span className="text-graphite">
                    ; {reading} {reading === 1 ? 'is' : 'are'} still being read
                  </span>
                )}
                .
              </p>
              <ul>
                {items.slice(0, 5).map((document) => (
                  <li key={document.id} className="relative flex items-center gap-3 border-b border-rule px-5 py-3 transition-colors last:border-b-0 hover:bg-paper/70">
                    <DocumentIcon className="shrink-0 text-graphite" />
                    {/* The title is the link; the stretched area makes the whole row clickable. */}
                    <Link to={`/documents/${document.id}`} className="line-clamp-1 flex-1 after:absolute after:inset-0">
                      {document.title}
                    </Link>
                    <span className="shrink-0 text-sm text-graphite">{kindOf(document.original_filename)}</span>
                    <StatusDot status={document.status} />
                  </li>
                ))}
              </ul>
              {items.length > 5 && (
                <p className="border-t border-rule px-5 py-2.5 text-sm text-graphite">
                  and {items.length - 5} more
                </p>
              )}
            </div>
          )}
          {failed.length > 0 && (
            <p className="text-sm text-pencil">
              {failed.length === 1 ? 'One document could not be read.' : `${failed.length} documents could not be read.`} Open it to try again.
            </p>
          )}
        </section>
      </div>
    </div>
  )
}

const DOT: Record<DocumentStatus, string> = {
  uploaded: 'bg-graphite animate-pulse',
  processing: 'bg-graphite animate-pulse',
  ready: 'bg-proof',
  failed: 'bg-pencil',
}

function StatusDot({ status }: { status: DocumentStatus }) {
  return (
    <span className="flex shrink-0 items-center gap-1.5 text-sm text-graphite">
      <span aria-hidden="true" className={`size-2 rounded-full ${DOT[status]}`} />
      <span className="sr-only sm:not-sr-only">{STATUS[status].label}</span>
    </span>
  )
}
