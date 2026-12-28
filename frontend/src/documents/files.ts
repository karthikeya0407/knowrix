/** What the API accepts (backend/app/core/files.py), checked before uploading so the person
 * hears at once instead of after sending 25 MB. The API checks again; it is the authority. */

export const EXTENSIONS = ['.pdf', '.docx', '.txt', '.md', '.markdown', '.html', '.htm']
export const ACCEPT = EXTENSIONS.join(',')
export const MAX_BYTES = 25 * 1024 * 1024

export function fileProblem(file: File): string | null {
  const name = file.name.toLowerCase()
  if (!EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return 'Knowrix reads PDF, Word (.docx), Markdown, HTML and plain text files.'
  }
  if (file.size > MAX_BYTES) return `The file is ${formatBytes(file.size)}; the limit is 25 MB.`
  if (file.size === 0) return 'The file is empty.'
  return null
}

const units = ['bytes', 'KB', 'MB', 'GB']

/** The kind of file, from its name, for display: "PDF", "Word", "Markdown"… */
export function kindOf(filename: string | null | undefined): string {
  const extension = (filename ?? '').toLowerCase().split('.').pop() ?? ''
  const kinds: Record<string, string> = { pdf: 'PDF', docx: 'Word', md: 'Markdown', markdown: 'Markdown', html: 'HTML', htm: 'HTML', txt: 'Text' }
  return kinds[extension] ?? ''
}

export function formatBytes(bytes: number): string {
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  const digits = unit === 0 || value >= 10 ? 0 : 1
  return `${Number(value.toFixed(digits))} ${units[unit]}`
}

export const dates = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })
export const dateTimes = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
