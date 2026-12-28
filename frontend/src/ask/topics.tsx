import { useQuery } from '@tanstack/react-query'

import { getChunks, listDocuments } from '../api/endpoints'

/** A topic a document covers, taken from its own headings, and a question that asks about it. */
export type Topic = { label: string; question: string }

const MAX_TOPICS = 8
const MAX_DOCUMENTS = 3
// A heading worth offering: one to four words of letters, like "EDUCATION" or "Booking".
// Names, job titles with commas, project titles with "|" and long sentences are left out.
const HEADING = /^[\p{L}][\p{L}&'\- ]{1,38}$/u

/** Topics from chunk metadata (each chunk records the headings it sits under), in reading
 * order, without repeats. The question uses no other content words, so Knowrix's evidence check
 * matches it against the heading (KI-100, KI-101). */
export function topicsFrom(metadata: Record<string, unknown>[], skip: string[] = []): Topic[] {
  // A document's own title ("leave-policy" or "Leave policy") is not a topic within it.
  const seen = new Set(skip.map(normalise))
  const topics: Topic[] = []
  for (const meta of metadata) {
    const sections = Array.isArray(meta.sections) ? meta.sections : [meta.section]
    for (const raw of sections) {
      if (typeof raw !== 'string') continue
      const heading = raw.trim()
      const words = heading.split(/\s+/)
      if (!HEADING.test(heading) || words.length > 4) continue
      const label = heading === heading.toUpperCase() ? titleCase(heading) : heading
      const key = normalise(label)
      if (seen.has(key)) continue
      seen.add(key)
      topics.push({ label, question: `Tell me about ${label}` })
    }
  }
  return topics.slice(0, MAX_TOPICS)
}

function normalise(text: string): string {
  return text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
}

function titleCase(text: string): string {
  return text
    .toLowerCase()
    .split(' ')
    .map((word, index) =>
      index > 0 && ['and', 'of', 'the', 'in', 'for', 'to'].includes(word) ? word : word.charAt(0).toUpperCase() + word.slice(1),
    )
    .join(' ')
}

/** Topics of one document, or of the newest ready documents. Empty while loading or on error:
 * suggestions are a help, never in the way. */
export function useTopics(documentId?: string) {
  return useQuery({
    queryKey: ['topics', documentId ?? 'all'],
    staleTime: 5 * 60_000,
    queryFn: async () => {
      let ids: { id: string; title: string }[]
      if (documentId) {
        ids = [{ id: documentId, title: '' }]
      } else {
        const documents = await listDocuments(20, 0)
        ids = documents.items.filter((d) => d.status === 'ready').slice(0, MAX_DOCUMENTS)
      }
      const pages = await Promise.all(ids.map((d) => getChunks(d.id, 100, 0).catch(() => null)))
      const metadata = pages.flatMap((page) => page?.chunks.map((c) => c.metadata as Record<string, unknown>) ?? [])
      return topicsFrom(metadata, ids.map((d) => d.title))
    },
  })
}

/** The topics as buttons that ask about them. */
export function Topics({ topics, onPick, label = 'Try asking about' }: { topics: Topic[]; onPick: (question: string) => void; label?: string }) {
  if (topics.length === 0) return null
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-graphite">{label}</p>
      <ul className="flex flex-wrap gap-2">
        {topics.map((topic) => (
          <li key={topic.label}>
            <button
              type="button"
              onClick={() => onPick(topic.question)}
              className="rounded-full border border-rule bg-sheet px-3.5 py-1.5 text-sm font-bold text-ink transition-colors hover:border-ink"
            >
              {topic.label}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
