import type { DocumentStatus, ProcessingJob } from '../api/endpoints'

/** Statuses in words (colour is never the only signal). */
export const STATUS: Record<DocumentStatus, { label: string; tone: string }> = {
  uploaded: { label: 'Waiting to be read', tone: 'text-graphite' },
  processing: { label: 'Reading…', tone: 'text-graphite' },
  ready: { label: 'Ready', tone: 'text-proof' },
  failed: { label: 'Could not be read', tone: 'text-pencil' },
}

export const inProgress = (status: DocumentStatus) => status === 'uploaded' || status === 'processing'

/** The two processing steps, named for what they do for the person. */
export const STEPS: Record<ProcessingJob['job_type'], string> = {
  ingestion: 'Reading the text',
  embedding: 'Preparing it for questions',
}

export const JOB_STATE: Record<ProcessingJob['status'], string> = {
  queued: 'waiting',
  running: 'in progress',
  succeeded: 'done',
  failed: 'failed',
}
