/** Metric names in words (the technical name stays visible for people who know it). */
const NAMES: Record<string, string> = {
  mrr: 'How high the first relevant passage ranks',
  context_recall: 'Evidence given to the model',
  context_precision: 'Share of the context that was relevant',
  abstention_accuracy: 'Right decision to answer or not',
  faithfulness: 'Statements backed by the passages',
  citation_support: 'Citations that support their statement',
  citation_validity: 'Citations that point to real passages',
  citation_coverage: 'Statements with a citation',
  citation_correctness: 'Citations to the right passage',
  answer_relevance: 'Answer on the question',
}

export function metricName(key: string): string {
  const k = key.match(/^(recall|precision|ndcg)@(\d+)$/)
  if (k) {
    const [, kind, n] = k
    if (kind === 'recall') return `Evidence found in the top ${n}`
    if (kind === 'precision') return `Relevant share of the top ${n}`
    return `Ranking quality of the top ${n}`
  }
  return NAMES[key] ?? key.replace(/_/g, ' ')
}

/** Metrics in a stable, meaningful order: retrieval first, then answers. */
export function sortMetrics(keys: string[]): string[] {
  const order = (key: string) => {
    const k = key.match(/^(recall|precision|ndcg)@(\d+)$/)
    if (k) return ['recall', 'precision', 'ndcg'].indexOf(k[1]) * 100 + Number(k[2])
    const fixed = ['mrr', 'context_recall', 'context_precision', 'abstention_accuracy', 'faithfulness', 'citation_support', 'citation_validity', 'citation_coverage', 'citation_correctness', 'answer_relevance']
    const index = fixed.indexOf(key)
    return 1000 + (index === -1 ? 99 : index)
  }
  return [...keys].sort((a, b) => order(a) - order(b) || a.localeCompare(b))
}

export const score = (value: number | null | undefined) => (value === null || value === undefined ? '—' : value.toFixed(3))
export const signed = (value: number) => `${value > 0 ? '+' : value < 0 ? '−' : '±'}${Math.abs(value).toFixed(3)}`

export const RUN_STATUS: Record<string, { label: string; tone: string }> = {
  queued: { label: 'Waiting', tone: 'text-graphite' },
  running: { label: 'Running', tone: 'text-graphite' },
  succeeded: { label: 'Finished', tone: 'text-proof' },
  failed: { label: 'Failed', tone: 'text-pencil' },
}

export const VERDICT: Record<string, { label: string; tone: string }> = {
  improved: { label: 'Better', tone: 'text-proof font-bold' },
  regressed: { label: 'Worse', tone: 'text-pencil font-bold' },
  no_clear_change: { label: 'No clear change', tone: 'text-graphite' },
  too_few_questions: { label: 'Too few questions to tell', tone: 'text-graphite' },
}
