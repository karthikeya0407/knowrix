import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { Link, NavLink, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'

import { ApiError } from '../api/client'
import { ask, getDocument, listConversations, listDocuments, listMessages } from '../api/endpoints'
import type { ChatResponse, Message } from '../api/endpoints'
import { AnswerText, Evidence, NotFound, Notes } from '../ask/Answer'
import type { AnswerView } from '../ask/Answer'
import { Topics, useTopics } from '../ask/topics'
import type { Topic } from '../ask/topics'
import { CheckIcon, CopyIcon } from '../components/icons'
import { Button, ErrorNote } from '../components/ui'
import { dates } from '../documents/files'

const MAX_QUESTION = 2000

type Pending = {
  question: string
  // The conversation this answer belongs to (unknown until a new one is created).
  conversationId?: string
  phase: 'searching' | 'writing' | 'done' | 'failed' | 'stopped'
  text: string
  citations: number
  response?: ChatResponse
  error?: unknown
}

export function Ask() {
  const { conversationId } = useParams()
  const [params] = useSearchParams()
  const documentId = params.get('document') ?? undefined
  const navigate = useNavigate()
  const queries = useQueryClient()
  const [pending, setPending] = useState<Pending | null>(null)
  const stopper = useRef<AbortController | null>(null)
  const streaming = pending?.phase === 'searching' || pending?.phase === 'writing'

  const conversations = useQuery({ queryKey: ['conversations'], queryFn: () => listConversations() })
  const messages = useQuery({
    queryKey: ['conversation', conversationId, 'messages'],
    queryFn: () => listMessages(conversationId!),
    enabled: Boolean(conversationId) && !streaming,
  })
  const library = useQuery({ queryKey: ['documents', 'count'], queryFn: () => listDocuments(1, 0) })
  const scope = useQuery({
    queryKey: ['document', documentId],
    queryFn: () => getDocument(documentId!),
    enabled: Boolean(documentId),
  })
  const topics = useTopics(documentId).data ?? []

  // Opening another conversation (or a new one) drops an answer that belongs elsewhere and
  // stops it. The answer's own move from /ask to its new conversation's address is not that.
  const lastRoute = useRef(conversationId)
  useEffect(() => {
    if (lastRoute.current === conversationId) return
    lastRoute.current = conversationId
    setPending((p) => {
      if (!p || p.conversationId === conversationId) return p
      stopper.current?.abort()
      return null
    })
  }, [conversationId])

  // Leaving the page stops an answer still being written. React's development mode unmounts
  // and mounts each page once more on purpose; waiting a moment tells that apart from leaving,
  // so a question handed over from the home page is not cancelled.
  const mounted = useRef(false)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      setTimeout(() => {
        if (!mounted.current) stopper.current?.abort()
      }, 0)
    }
  }, [])

  // Once history includes the new answer, history draws it.
  useEffect(() => {
    const id = pending?.response?.message_id
    if (id && messages.data?.items.some((m) => m.id === id)) setPending(null)
  }, [messages.data, pending?.response?.message_id])

  // Keep the newest exchange in view while it is asked and answered.
  const end = useRef<HTMLDivElement>(null)
  const phase = pending?.phase
  const length = pending?.text.length ?? 0
  useEffect(() => {
    if (!phase) return
    const smooth = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    end.current?.scrollIntoView?.({ block: 'end', behavior: smooth ? 'smooth' : 'auto' })
  }, [phase, length])

  // A question typed on the home page arrives here and is asked once.
  const location = useLocation()
  const handedOver = (location.state as { question?: string } | null)?.question
  const asked = useRef(false)
  useEffect(() => {
    if (handedOver && !asked.current) {
      asked.current = true
      navigate(location.pathname + location.search, { replace: true, state: null })
      void send(handedOver)
    }
    // send is stable enough for a one-time hand-over; re-running would ask twice.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [handedOver])

  async function send(question: string) {
    const controller = new AbortController()
    stopper.current = controller
    setPending({ question, conversationId, phase: 'searching', text: '', citations: 0 })
    let target = conversationId
    try {
      await ask(question, { conversationId, documentId, signal: controller.signal }, {
        sources: (id) => {
          target = id
          // Belongs to this conversation now, before the address moves to it.
          setPending((p) => p && { ...p, conversationId: id })
          if (!conversationId) navigate(`/ask/${id}${documentId ? `?document=${documentId}` : ''}`, { replace: true })
          setPending((p) => p && { ...p, phase: 'writing' })
        },
        delta: (text) => setPending((p) => p && { ...p, text: p.text + text }),
        citation: () => setPending((p) => p && { ...p, citations: p.citations + 1 }),
        done: (response) => setPending((p) => p && { ...p, phase: 'done', response }),
        error: (message) => setPending((p) => p && { ...p, phase: 'failed', error: message }),
      })
    } catch (error) {
      const stopped = error instanceof DOMException && error.name === 'AbortError'
      setPending((p) => p && { ...p, phase: stopped ? 'stopped' : 'failed', error: stopped ? undefined : error })
    } finally {
      stopper.current = null
      void queries.invalidateQueries({ queryKey: ['conversations'] })
      if (target) void queries.invalidateQueries({ queryKey: ['conversation', target, 'messages'] })
    }
  }

  const history = (messages.data?.items ?? []).filter(
    (m) => m.id !== pending?.response?.message_id && m.id !== pending?.response?.question_message_id,
  )
  const empty = !conversationId && !pending
  const noDocuments = library.isSuccess && library.data.total === 0

  return (
    <div className="flex flex-col gap-6 lg:flex-row lg:gap-10">
      <ConversationList activeId={conversationId} items={conversations.data?.items ?? []} />

      <section aria-labelledby="ask-title" className="flex min-w-0 flex-1 flex-col gap-8">
        <div className="flex flex-col gap-1">
          {/* In a conversation the questions themselves head the page; the title stays for
              screen readers and the browser tab. */}
          <h1 id="ask-title" className={empty ? 'text-2xl font-bold' : 'sr-only'}>
            {empty ? 'Ask your documents' : (conversations.data?.items.find((c) => c.id === conversationId)?.title ?? pending?.question ?? 'Conversation')}
          </h1>
          {documentId && (
            <p className="text-graphite">
              Answering only from “{scope.data?.title ?? 'one document'}”.{' '}
              <Link to={conversationId ? `/ask/${conversationId}` : '/ask'} className="font-bold text-ink underline underline-offset-4">
                Use all documents
              </Link>
            </p>
          )}
        </div>

        {empty && (
          <div className="max-w-[60ch] text-graphite">
            {noDocuments ? (
              <p>
                Knowrix answers from your documents, and you have none yet.{' '}
                <Link to="/documents" className="font-bold text-ink underline underline-offset-4">
                  Upload a document
                </Link>{' '}
                first.
              </p>
            ) : (
              <div className="flex flex-col gap-5">
                <p>
                  Ask a question in your own words. Every answer shows the passages it came from, and
                  when your documents do not say, Knowrix tells you instead of guessing.
                </p>
                <Topics topics={topics} onPick={(question) => void send(question)} />
              </div>
            )}
          </div>
        )}

        <ErrorNote error={messages.error} />
        <ol className="flex flex-col gap-10">
          {pairs(history).map(([question, answer]) => (
            <Exchange
              key={question?.id ?? answer?.id}
              question={question?.content}
              view={answer ? fromMessage(answer) : null}
              topics={topics}
              onAsk={streaming ? undefined : (q) => void send(q)}
            />
          ))}
          {pending && <PendingExchange pending={pending} topics={topics} onAsk={streaming ? undefined : (q) => void send(q)} />}
        </ol>
        <div ref={end} aria-hidden="true" className="scroll-mb-52" />

        <Composer
          disabled={noDocuments}
          streaming={streaming}
          onSend={send}
          onStop={() => stopper.current?.abort()}
        />
      </section>
    </div>
  )
}

function ConversationList({ activeId, items }: { activeId?: string; items: { id: string; title: string | null; updated_at: string }[] }) {
  const list = (
    <ul className="flex flex-col">
      {items.map((conversation) => (
        <li key={conversation.id}>
          <NavLink
            to={`/ask/${conversation.id}`}
            className={`block border-l-2 py-1.5 pl-3 ${conversation.id === activeId ? 'border-ink font-bold text-ink' : 'border-transparent text-graphite hover:text-ink'}`}
          >
            <span className="line-clamp-2">{conversation.title || 'Untitled conversation'}</span>
            <span className="block text-sm font-normal text-graphite">{dates.format(new Date(conversation.updated_at))}</span>
          </NavLink>
        </li>
      ))}
    </ul>
  )
  return (
    <aside aria-label="Conversations" className="flex shrink-0 flex-col gap-3 lg:w-56">
      <Link to="/ask" className="self-start font-bold underline underline-offset-4">
        New conversation
      </Link>
      {items.length > 0 && (
        <>
          <details className="lg:hidden">
            <summary className="cursor-pointer text-graphite">Earlier conversations ({items.length})</summary>
            <div className="mt-2">{list}</div>
          </details>
          <div className="hidden lg:block">{list}</div>
        </>
      )}
    </aside>
  )
}

function pairs(messages: Message[]): [Message | undefined, Message | undefined][] {
  const result: [Message | undefined, Message | undefined][] = []
  for (const message of messages) {
    if (message.role === 'user') result.push([message, undefined])
    else if (result.length > 0 && !result[result.length - 1][1]) result[result.length - 1][1] = message
    else result.push([undefined, message])
  }
  return result
}

function fromMessage(message: Message): AnswerView {
  return {
    content: message.content,
    status: message.status,
    citations: message.citations,
    abstention: message.abstention,
  }
}

function fromResponse(response: ChatResponse): AnswerView {
  return {
    content: response.answer,
    status: response.status,
    citations: response.citations,
    segments: response.segments,
    abstention: response.abstention,
    conflicts: response.conflicts,
    missingTerms: response.evidence.unknown_terms,
  }
}

function Question({ text }: { text: string }) {
  return <p className="max-w-[68ch] border-l-4 border-ink pl-4 text-lg font-bold whitespace-pre-wrap">{text}</p>
}

type Followups = { topics: Topic[]; onAsk?: (question: string) => void }

function Exchange({ question, view, topics, onAsk }: { question?: string; view: AnswerView | null } & Followups) {
  const [active, setActive] = useState<number | null>(null)
  return (
    <li className="flex flex-col gap-4">
      {question && <Question text={question} />}
      {view &&
        (view.status === 'not_found' || view.status === 'refused' ? (
          <div className="flex max-w-[68ch] flex-col gap-4">
            <NotFound view={view} />
            {onAsk && <Topics topics={topics} onPick={onAsk} label="Your documents cover these topics" />}
          </div>
        ) : (
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_24rem]">
            <div className="flex max-w-[68ch] flex-col gap-3">
              <AnswerBar view={view} />
              <AnswerText view={view} active={active} onActive={setActive} />
              <Notes view={view} />
            </div>
            <Evidence citations={view.citations} active={active} onActive={setActive} />
          </div>
        ))}
    </li>
  )
}

function PendingExchange({ pending, topics, onAsk }: { pending: Pending } & Followups) {
  if (pending.response) return <Exchange question={pending.question} view={fromResponse(pending.response)} topics={topics} onAsk={onAsk} />
  const working = pending.phase === 'searching' || pending.phase === 'writing'
  return (
    <li className="flex flex-col gap-4" aria-busy={working}>
      <Question text={pending.question} />
      <div className="flex max-w-[68ch] flex-col gap-3" aria-live="polite">
        {working && <Progress phase={pending.phase} citations={pending.citations} />}
        {pending.phase === 'searching' && <p className="sr-only">Searching your documents…</p>}
        {pending.text && <p className="text-lg leading-relaxed whitespace-pre-line">{pending.text}</p>}
        {pending.phase === 'stopped' && <p className="text-graphite">You stopped this answer.</p>}
        {pending.phase === 'failed' && (
          <ErrorNote error={pending.error instanceof ApiError ? pending.error : new ApiError(503, 'service_unavailable', String(pending.error ?? 'The answer could not be written.'))} />
        )}
      </div>
    </li>
  )
}

const STEPS = ['Searching your documents', 'Checking the evidence', 'Writing the answer'] as const

/** Where the answer is: found passages arrive with the first event, then writing starts. */
function Progress({ phase, citations }: { phase: Pending['phase']; citations: number }) {
  const current = phase === 'searching' ? 0 : 2
  return (
    <ol aria-label="Progress" className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
      {STEPS.map((step, index) => {
        const done = index < current
        const now = index === current
        return (
          <li key={step} className={`flex items-center gap-2 ${now ? 'font-bold text-ink' : done ? 'text-proof' : 'text-graphite/70'}`}>
            <span
              aria-hidden="true"
              className={`grid size-5 place-items-center rounded-full border ${
                done ? 'border-proof bg-proof text-sheet' : now ? 'border-ink' : 'border-rule'
              }`}
            >
              {done ? <CheckIcon width={12} height={12} strokeWidth={3} /> : now ? <span className="size-2 animate-pulse rounded-full bg-ink" /> : null}
            </span>
            {step}
            {now && index === 2 && citations > 0 ? `, ${citations} ${citations === 1 ? 'citation' : 'citations'} so far` : ''}
            {now ? '…' : ''}
          </li>
        )
      })}
    </ol>
  )
}

const SUPPORT: Record<string, { label: string; tone: string }> = {
  answered: { label: 'Backed by your documents', tone: 'border-proof/30 bg-proof/10 text-proof' },
  supported: { label: 'Backed by your documents', tone: 'border-proof/30 bg-proof/10 text-proof' },
  partially_supported: { label: 'Partly backed by your documents', tone: 'border-rule bg-paper text-graphite' },
  unverified: { label: 'Not checked against your documents', tone: 'border-pencil/30 bg-pencil/5 text-pencil' },
}

/** How well the answer is backed, and a button to copy it. */
function AnswerBar({ view }: { view: AnswerView }) {
  const [copied, setCopied] = useState(false)
  const support = SUPPORT[view.status ?? ''] ?? null
  const sources = new Set(view.citations.map((c) => c.rank)).size
  async function copy() {
    try {
      await navigator.clipboard.writeText(view.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-3">
      {support && <span className={`rounded-full border px-2.5 py-0.5 text-sm font-bold ${support.tone}`}>{support.label}</span>}
      {sources > 0 && (
        <span className="text-sm text-graphite">
          {sources} {sources === 1 ? 'source' : 'sources'}
        </span>
      )}
      <button
        type="button"
        onClick={copy}
        className="ml-auto inline-flex items-center gap-1.5 rounded-control px-2 py-1 text-sm text-graphite hover:bg-sheet hover:text-ink"
      >
        {copied ? <CheckIcon width={15} height={15} /> : <CopyIcon width={15} height={15} />}
        <span aria-live="polite">{copied ? 'Copied' : 'Copy answer'}</span>
      </button>
    </div>
  )
}

function Composer({ disabled, streaming, onSend, onStop }: { disabled: boolean; streaming: boolean; onSend: (question: string) => void; onStop: () => void }) {
  const [question, setQuestion] = useState('')
  const trimmed = question.trim()

  function submit(event?: FormEvent) {
    event?.preventDefault()
    if (!trimmed || streaming || disabled || trimmed.length > MAX_QUESTION) return
    onSend(trimmed)
    setQuestion('')
  }

  function onKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event)
  }

  return (
    <form onSubmit={submit} className="sticky bottom-0 -mx-1 flex flex-col gap-2 bg-paper/85 px-1 pt-2 pb-4 backdrop-blur-sm">
      <label htmlFor="question" className="sr-only">
        Your question
      </label>
      <textarea
        id="question"
        rows={3}
        value={question}
        disabled={disabled}
        onChange={(event) => setQuestion(event.target.value)}
        onKeyDown={onKey}
        placeholder="Ask a question about your documents"
        className="w-full resize-y rounded-control border border-rule bg-sheet px-4 py-3 text-lg placeholder:text-graphite/70 focus-visible:border-ink disabled:opacity-60"
      />
      <div className="flex items-center justify-between gap-4">
        <p className="text-sm text-graphite">
          {trimmed.length > MAX_QUESTION - 200
            ? `${trimmed.length} of ${MAX_QUESTION} characters`
            : 'Enter to ask, Shift+Enter for a new line'}
        </p>
        {streaming ? (
          <Button type="button" variant="quiet" onClick={onStop}>
            Stop answering
          </Button>
        ) : (
          <Button type="submit" disabled={!trimmed || disabled || trimmed.length > MAX_QUESTION}>
            Ask
          </Button>
        )}
      </div>
    </form>
  )
}
