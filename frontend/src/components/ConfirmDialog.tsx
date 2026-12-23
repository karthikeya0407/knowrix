import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'

import { Button, ErrorNote } from './ui'

/** A modal question built on <dialog>: the browser keeps focus inside and Escape cancels. */
export function ConfirmDialog({
  open,
  title,
  children,
  confirm,
  cancel,
  busy,
  error,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  children: ReactNode
  confirm: string
  cancel: string
  busy?: boolean
  error?: unknown
  onConfirm: () => void
  onCancel: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (open && !element.open) element.showModal?.()
    if (!open && element.open) element.close?.()
  }, [open])

  return (
    <dialog
      ref={dialog}
      aria-labelledby="confirm-title"
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onCancel()
      }}
      className="m-auto w-[min(32rem,calc(100vw-2rem))] bg-sheet p-0 text-ink backdrop:bg-ink/40"
    >
      {open && (
        <div className="flex flex-col gap-4 p-6">
          <h2 id="confirm-title" className="text-xl font-bold">
            {title}
          </h2>
          <div className="text-graphite">{children}</div>
          <ErrorNote error={error} />
          <div className="flex flex-wrap justify-end gap-3">
            <Button variant="quiet" onClick={onCancel} disabled={busy} autoFocus>
              {cancel}
            </Button>
            <Button variant="danger" onClick={onConfirm} busy={busy}>
              {confirm}
            </Button>
          </div>
        </div>
      )}
    </dialog>
  )
}
