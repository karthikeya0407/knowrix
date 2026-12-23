import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { listConversations, listDocuments } from '../api/endpoints'
import { useSession } from '../auth/session'
import { Button, ErrorNote } from '../components/ui'
import { dates } from '../documents/files'
import { inProgress } from '../documents/status'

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

  const items = documents.data?.items ?? []
  const ready = items.filter((d) => d.status === 'ready').length
  const reading = items.filter((d) => inProgress(d.status)).length
  const failed = items.filter((d) => d.status === 'failed')
  const recent = (conversations.data?.items ?? []).slice(0, 5)
  const name = session.status === 'signed-in' ? session.user.full_name?.split(' ')[0] : undefined

  function submit(event: FormEvent) {
    event.preventDefault()
    const trimmed = question.trim()
    if (trimmed) navigate('/ask', { state: { question: trimmed } })
  }

  return (
    <div className="flex flex-col gap-12">
      <section aria-labelledby="home-title" className="flex max-w-3xl flex-col gap-4">
        <h1 id="home-title" className="text-2xl font-bold">
          {name ? `What would you like to know, ${name}?` : 'What would you like to know?'}
        </h1>
        {documents.isSuccess && items.length === 0 ? (
          <p className="text-graphite">
            Knowrix answers from your documents.{' '}
            <Link to="/documents" className="font-bold text-ink underline underline-offset-4">
              Upload your first document
            </Link>{' '}
            to start.
          </p>
        ) : (
          <form onSubmit={submit} className="flex gap-3">
            <label htmlFor="home-question" className="sr-only">
              Your question
            </label>
            <input
              id="home-question"
              value={question}
              maxLength={2000}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask a question about your documents"
              className="min-w-0 flex-1 rounded-control border border-rule bg-sheet px-4 py-3 text-lg placeholder:text-graphite/70 focus-visible:border-ink"
            />
            <Button type="submit" disabled={!question.trim()}>
              Ask
            </Button>
          </form>
        )}
      </section>

      <div className="grid gap-12 lg:grid-cols-2">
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
            <p className="text-graphite">Your questions and their answers will be kept here.</p>
          )}
          {recent.length > 0 && (
            <ul className="bg-sheet">
              {recent.map((conversation) => (
                <li key={conversation.id} className="border-b border-rule last:border-b-0">
                  <Link to={`/ask/${conversation.id}`} className="flex items-baseline justify-between gap-4 px-5 py-3 hover:bg-paper/60">
                    <span className="line-clamp-1 font-bold">{conversation.title || 'Untitled conversation'}</span>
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
          {documents.isSuccess && (
            <div className="flex flex-col gap-3 bg-sheet px-5 py-4">
              <p>
                <span className="font-bold text-proof">{ready}</span>{' '}
                {ready === 1 ? 'document is' : 'documents are'} ready for questions
                {reading > 0 && (
                  <span className="text-graphite">
                    ; {reading} {reading === 1 ? 'is' : 'are'} still being read
                  </span>
                )}
                .
              </p>
              {failed.length > 0 && (
                <div>
                  <p className="text-pencil">{failed.length === 1 ? 'One document could not be read:' : `${failed.length} documents could not be read:`}</p>
                  <ul className="mt-1 list-disc pl-5">
                    {failed.slice(0, 5).map((document) => (
                      <li key={document.id}>
                        <Link to={`/documents/${document.id}`} className="underline underline-offset-4">
                          {document.title}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
