import { useId } from 'react'
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'

import { ApiError } from '../api/client'

export function Wordmark({ className = '', withMark = false }: { className?: string; withMark?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-2 text-lg font-bold tracking-[-0.01em] text-ink ${className}`}>
      {withMark && (
        // The mark: a page with a highlighted line, the product's idea in one picture.
        <svg viewBox="0 0 28 28" width="26" height="26" aria-hidden="true" focusable="false">
          <rect width="28" height="28" rx="6" fill="var(--color-ink)" />
          <rect x="6" y="15" width="16" height="6" rx="1" fill="var(--color-highlighter)" />
          <path d="M7 9h14M7 12h9" stroke="var(--color-paper)" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      )}
      Knowrix
    </span>
  )
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'quiet' | 'danger'
  busy?: boolean
}

export function Button({ variant = 'primary', busy = false, className = '', children, disabled, ...rest }: ButtonProps) {
  const look = {
    primary: 'bg-ink text-paper hover:bg-ink/90',
    quiet: 'bg-transparent text-ink underline underline-offset-4 decoration-rule hover:decoration-ink',
    danger: 'bg-pencil text-sheet hover:bg-pencil/90',
  }[variant]
  const shape = variant === 'quiet' ? 'px-0 py-1' : 'px-4 py-2 rounded-control'
  return (
    <button
      {...rest}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={`${shape} ${look} inline-flex items-center justify-center font-bold disabled:cursor-not-allowed disabled:opacity-60 ${className}`}
    >
      {children}
    </button>
  )
}

type FieldProps = InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: ReactNode }

export function Field({ label, hint, id, className = '', ...rest }: FieldProps) {
  const generated = useId()
  const inputId = id ?? generated
  const hintId = hint ? `${inputId}-hint` : undefined
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <label htmlFor={inputId} className="font-bold">
        {label}
      </label>
      <input
        {...rest}
        id={inputId}
        aria-describedby={hintId}
        className="rounded-control border border-rule bg-sheet px-3 py-2 text-ink placeholder:text-graphite/70 focus-visible:border-ink"
      />
      {hint && (
        <p id={hintId} className="text-sm text-graphite">
          {hint}
        </p>
      )}
    </div>
  )
}

/** An error from the API, as the API worded it, with the request ID for support. */
export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null
  const known = error instanceof ApiError
  const message = known ? error.message : 'Something went wrong. Try again.'
  const details = known ? error.details.map((d) => d.message).filter(Boolean) : []
  return (
    <div role="alert" className="border-l-4 border-pencil bg-sheet px-4 py-3">
      <p className="font-bold text-pencil">{message}</p>
      {details.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-sm">
          {details.map((detail, index) => (
            <li key={index}>{detail}</li>
          ))}
        </ul>
      )}
      {known && error.requestId && (
        <p className="mt-1 text-sm text-graphite">Request ID {error.requestId}</p>
      )}
    </div>
  )
}
