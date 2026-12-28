import type { ReactNode } from 'react'

import type { Abstention, Citation, Conflict, Segment } from '../api/endpoints'

/** What an answer needs to be drawn, whether it just streamed in or comes from history. */
export type AnswerView = {
  content: string
  status: string | null
  citations: Citation[]
  segments?: Segment[]
  abstention?: Abstention | null
  conflicts?: Conflict[]
  missingTerms?: string[]
}

type Hover = { active: number | null; onActive: (rank: number | null) => void }

/** The answer's text with a citation number after each supported statement. */
export function AnswerText({ view, active, onActive }: { view: AnswerView } & Hover) {
  const pieces = split(view)
  return (
    // pre-line keeps the model's paragraphs and list lines; spaces still collapse.
    <p className="text-lg leading-relaxed whitespace-pre-line">
      {pieces.map((piece, index) => (
        <span key={index}>
          {piece.unsupported ? (
            <span className="underline decoration-graphite decoration-dotted underline-offset-4">
              {formatted(piece.text, startsLine(pieces, index))}
              <span className="sr-only"> (not backed by your documents)</span>
            </span>
          ) : (
            formatted(piece.text, startsLine(pieces, index))
          )}
          {piece.ranks.map((rank) => (
            <Cite key={rank} rank={rank} active={active} onActive={onActive} />
          ))}
        </span>
      ))}
    </p>
  )
}

/** Whether piece `index` begins a line (the answer's start, or after a line break). */
function startsLine(pieces: Piece[], index: number): boolean {
  return index === 0 || pieces[index - 1].text.endsWith('\n')
}

/** The little formatting models write: "- " or "* " list lines become bullets and **bold**
 * becomes bold. A marker split across two cited pieces is dropped rather than shown. */
export function formatted(text: string, lineStart = true): ReactNode[] {
  const bulleted = text.replace(lineStart ? /(^|\n)[-*] /g : /(\n)[-*] /g, '$1• ')
  return bulleted.split(/(\*\*[^*\n]+\*\*)/g).map((part, index) =>
    /^\*\*[^*\n]+\*\*$/.test(part) ? (
      <strong key={index}>{part.slice(2, -2)}</strong>
    ) : (
      part.replaceAll('**', '')
    ),
  )
}

function Cite({ rank, active, onActive }: { rank: number } & Hover) {
  return (
    <a
      href={`#source-${rank}`}
      onMouseEnter={() => onActive(rank)}
      onMouseLeave={() => onActive(null)}
      onFocus={() => onActive(rank)}
      onBlur={() => onActive(null)}
      aria-label={`source ${rank}`}
      className={`ml-0.5 align-super text-sm font-bold no-underline ${active === rank ? 'rounded-sm bg-highlighter text-ink' : 'text-proof'}`}
    >
      {rank}
    </a>
  )
}

type Piece = { text: string; ranks: number[]; unsupported: boolean }

/** Cut the answer at the end of each cited range (from segments when the answer just arrived,
 * else from the citations' positions in the answer, as stored in history). */
export function split(view: AnswerView): Piece[] {
  const { content } = view
  if (view.segments && view.segments.length > 0) {
    const pieces: Piece[] = []
    let cursor = 0
    for (const segment of [...view.segments].sort((a, b) => a.start - b.start)) {
      if (segment.start > cursor) pieces.push({ text: content.slice(cursor, segment.start), ranks: [], unsupported: false })
      pieces.push({
        text: content.slice(segment.start, segment.end),
        ranks: [...new Set(segment.citations)].sort((a, b) => a - b),
        unsupported: !segment.supported && view.status === 'partially_supported',
      })
      cursor = Math.max(cursor, segment.end)
    }
    if (cursor < content.length) pieces.push({ text: content.slice(cursor), ranks: [], unsupported: false })
    return pieces
  }
  const ends = new Map<number, Set<number>>()
  for (const citation of view.citations) {
    if (citation.answer_end === null || citation.answer_end === undefined) continue
    const end = Math.min(Math.max(citation.answer_end, 0), content.length)
    ends.set(end, (ends.get(end) ?? new Set()).add(citation.rank))
  }
  const pieces: Piece[] = []
  let cursor = 0
  for (const end of [...ends.keys()].sort((a, b) => a - b)) {
    pieces.push({ text: content.slice(cursor, end), ranks: [...ends.get(end)!].sort((a, b) => a - b), unsupported: false })
    cursor = end
  }
  if (cursor < content.length || pieces.length === 0) pieces.push({ text: content.slice(cursor), ranks: [], unsupported: false })
  return pieces
}

/** One passage per citation number, the quoted words highlighted inside the passage. */
export function Evidence({ citations, active, onActive }: { citations: Citation[] } & Hover) {
  const byRank = new Map<number, Citation>()
  for (const citation of citations) if (!byRank.has(citation.rank)) byRank.set(citation.rank, citation)
  const cards = [...byRank.values()].sort((a, b) => a.rank - b.rank)
  if (cards.length === 0) return null
  return (
    <ol aria-label="Sources" className="flex flex-col gap-3">
      {cards.map((citation) => (
        <li
          key={citation.rank}
          id={`source-${citation.rank}`}
          tabIndex={-1}
          onMouseEnter={() => onActive(citation.rank)}
          onMouseLeave={() => onActive(null)}
          className={`bg-sheet px-5 py-4 outline-offset-0 ${active === citation.rank ? 'outline-2 outline-ink' : ''}`}
        >
          <p className="text-sm text-graphite">
            <span className="font-bold text-proof">{citation.rank}</span> {place(citation)}
            {citation.source_status !== 'current' && (
              <span className="ml-1 text-pencil">
                {citation.source_status === 'deleted' ? '(document deleted since)' : '(a newer version exists)'}
              </span>
            )}
          </p>
          <p className="passage mt-1">{highlighted(citation)}</p>
        </li>
      ))}
    </ol>
  )
}

function place(citation: Citation): string {
  const parts = [citation.document_title ?? citation.filename ?? 'A deleted document']
  if (citation.page_number !== null && citation.page_number !== undefined) parts.push(`page ${citation.page_number}`)
  else if (citation.section) parts.push(citation.section)
  return parts.join(', ')
}

/** The passage with the quote marked; just the quote when the passage is not stored. The
 * quote and the passage may differ in spaces and line breaks, so whitespace is matched loosely. */
export function highlighted(citation: Citation): ReactNode {
  const passage = citation.passage
  const quote = citation.quote.trim()
  if (!passage) return <mark>{quote}</mark>
  const found = findLoosely(passage, quote)
  if (!found) {
    return (
      <>
        <mark>{quote}</mark>
        <span className="mt-2 block text-graphite">{passage}</span>
      </>
    )
  }
  const [start, end] = found
  return (
    <>
      {passage.slice(0, start)}
      <mark>{passage.slice(start, end)}</mark>
      {passage.slice(end)}
    </>
  )
}

/** Where `quote` occurs in `text` if runs of whitespace may differ: [start, end) or null. */
export function findLoosely(text: string, quote: string): [number, number] | null {
  const words = quote.split(/\s+/).filter(Boolean)
  if (words.length === 0) return null
  const pattern = new RegExp(words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+'))
  const match = pattern.exec(text)
  return match ? [match.index, match.index + match[0].length] : null
}

const ABSTAINED: Record<Abstention['reason'], string> = {
  no_results: 'Nothing in your documents matches this question.',
  low_relevance: 'Your documents do not seem to cover this.',
  unknown_terms: 'Your documents never mention some of the words in this question.',
  model_not_found: 'The passages Knowrix found do not answer this.',
  no_valid_citations: 'Knowrix could not back an answer with your documents, so it is not showing one.',
  refused: 'This question cannot be answered.',
}

/** "Not found" is an absence, not an error: a dashed outline, in graphite. */
export function NotFound({ view }: { view: AnswerView }) {
  const reason = view.abstention ? ABSTAINED[view.abstention.reason] : null
  return (
    <div className="border border-dashed border-graphite/60 px-5 py-4">
      <p className="text-lg font-bold">Not found in your documents</p>
      <p className="mt-1 text-graphite">{reason ?? view.content}</p>
      {view.missingTerms && view.missingTerms.length > 0 && (
        <p className="mt-1 text-graphite">Words with no match: {view.missingTerms.join(', ')}.</p>
      )}
      <p className="mt-2 text-sm text-graphite">Try other words, or upload a document that covers it.</p>
    </div>
  )
}

export function Notes({ view }: { view: AnswerView }) {
  const notes: ReactNode[] = []
  if (view.status === 'partially_supported') {
    notes.push('Parts of this answer are not backed by your documents; they are underlined with dots.')
  }
  if (view.status === 'unverified') notes.push('Knowrix could not check this answer against your documents.')
  for (const conflict of view.conflicts ?? []) {
    notes.push(
      <>
        Your documents disagree. Source {conflict.first.source} ({conflict.first.document_title}) says “
        {conflict.first.sentence}”; source {conflict.second.source} ({conflict.second.document_title}) says “
        {conflict.second.sentence}”.
        {conflict.newer_source ? ` Source ${conflict.newer_source} is newer.` : ''}
      </>,
    )
  }
  if (notes.length === 0) return null
  return (
    <ul className="flex flex-col gap-1 border-l-4 border-rule pl-4 text-graphite">
      {notes.map((note, index) => (
        <li key={index}>{note}</li>
      ))}
    </ul>
  )
}
