import { Download, LoaderCircle, X } from 'lucide-react'
import {
  useEffect,
  useId,
  useRef,
  useState,
  type AnchorHTMLAttributes,
  type ButtonHTMLAttributes,
  type ReactElement,
  type ReactNode,
  cloneElement,
} from 'react'
import { ApiError } from '../api/client'
import { useLive } from '../stores'

type Variant = 'primary' | 'secondary' | 'quiet' | 'danger'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-accent text-accent-ink hover:brightness-110',
  secondary: 'border border-line-strong bg-panel hover:bg-raised',
  quiet: 'text-muted hover:bg-raised hover:text-ink',
  danger: 'border border-critical text-critical hover:bg-critical/10',
}

export function Button({
  variant = 'secondary',
  busy = false,
  className = '',
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  return (
    <button
      type="button"
      disabled={disabled || busy}
      className={`inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-md px-3 font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {busy && <LoaderCircle size={15} className="animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function IconButton({
  label,
  className = '',
  active,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; active?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-pressed={active}
      title={label}
      className={`inline-flex size-8 shrink-0 items-center justify-center rounded-md hover:bg-raised hover:text-ink disabled:opacity-50 ${active ? 'bg-accent-soft text-accent' : 'text-muted'} ${className}`}
      {...rest}
    />
  )
}

/** A file the server prepares, such as a report. */
export function DownloadLink({
  label,
  ...rest
}: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; label: string }) {
  return (
    <a
      title={label}
      className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md border border-line-strong bg-panel px-3 font-medium hover:bg-raised"
      {...rest}
    >
      <Download size={15} aria-hidden />
      <span className="max-md:sr-only">{label}</span>
    </a>
  )
}

interface FieldControl {
  id?: string
  'aria-invalid'?: boolean
  'aria-describedby'?: string
}

export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string
  hint?: string
  error?: string
  children: ReactElement<FieldControl>
}) {
  const id = useId()
  const note = error ?? hint
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-medium">
        {label}
      </label>
      {cloneElement(children, {
        id,
        'aria-invalid': error ? true : undefined,
        'aria-describedby': note ? `${id}-note` : undefined,
      })}
      {note && (
        <p
          id={`${id}-note`}
          className={`mt-1 text-[13px] ${error ? 'text-critical' : 'text-muted'}`}
        >
          {note}
        </p>
      )}
    </div>
  )
}

/** A form beside a map. Without `onClose` it is the whole panel, with nothing to go back to. */
export function PanelForm({
  title,
  submitLabel = 'Guardar',
  busy,
  error,
  onSubmit,
  onClose,
  readOnly = false,
  children,
  extra,
}: {
  title: string
  submitLabel?: string
  busy: boolean
  error: unknown
  onSubmit: () => void
  onClose?: () => void
  readOnly?: boolean
  children: ReactNode
  extra?: ReactNode
}) {
  return (
    <form
      aria-label={title}
      className="space-y-4 p-4"
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit()
      }}
    >
      <h2 className="text-base font-semibold">{title}</h2>
      <fieldset disabled={readOnly} className="min-w-0 space-y-4">
        {children}
      </fieldset>
      <ErrorNote error={error} />
      <div className="flex gap-2">
        {!readOnly && (
          <Button type="submit" variant="primary" busy={busy}>
            {submitLabel}
          </Button>
        )}
        {onClose && <Button onClick={onClose}>{readOnly ? 'Volver' : 'Descartar'}</Button>}
      </div>
      {extra}
    </form>
  )
}

export function Dialog({
  title,
  onClose,
  children,
  footer,
  wide = false,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) {
      dialog.showModal()
      // The browser would focus the close button.
      dialog.querySelector<HTMLElement>('form :is(input, select, textarea)')?.focus()
    }
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      className={`m-auto max-h-[92vh] w-[calc(100vw-2rem)] rounded-lg border border-line-strong bg-panel p-0 text-ink ${wide ? 'max-w-4xl' : 'max-w-lg'}`}
    >
      <div className="flex max-h-[92vh] flex-col">
        <header className="flex items-center justify-between border-b border-line py-2 pr-2 pl-4">
          <h2 id={titleId} className="text-base font-semibold">
            {title}
          </h2>
          <IconButton label="Cerrar" onClick={onClose}>
            <X size={17} />
          </IconButton>
        </header>
        <div className="min-h-0 overflow-y-auto p-4">{children}</div>
        {footer && (
          <footer className="flex justify-end gap-2 border-t border-line px-4 py-3">
            {footer}
          </footer>
        )}
      </div>
    </dialog>
  )
}

export function ErrorNote({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (!error) return null
  const message = error instanceof Error ? error.message : 'Ocurrió un error inesperado.'
  return (
    <div role="alert" className="rounded-md border border-critical/60 bg-critical/10 px-3 py-2">
      <p>{message}</p>
      {onRetry && (
        <Button className="mt-2" onClick={onRetry}>
          Reintentar
        </Button>
      )}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-4 py-8 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-sm text-muted">{children}</div>}
    </div>
  )
}

export function Skeletons({ rows = 5, className = 'h-10' }: { rows?: number; className?: string }) {
  return (
    <div className="space-y-2 p-3" role="status" aria-label="Cargando">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className={`skeleton ${className}`} />
      ))}
    </div>
  )
}

export function Tabs<T extends string>({
  label,
  value,
  onChange,
  items,
}: {
  label: string
  value: T
  onChange: (value: T) => void
  items: { id: T; label: string; count?: number }[]
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="flex overflow-x-auto overflow-y-hidden border-b border-line px-2 [scrollbar-width:none]"
    >
      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          aria-pressed={value === item.id}
          onClick={() => onChange(item.id)}
          className={`h-10 border-b-2 px-2 whitespace-nowrap ${value === item.id ? 'border-accent font-semibold' : 'border-transparent text-muted hover:text-ink'}`}
        >
          {item.label}
          {item.count !== undefined && <span className="ml-1.5 text-muted">{item.count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Toasts() {
  const { toasts, dismiss } = useLive()
  return (
    <div aria-live="polite" className="fixed right-4 bottom-4 z-50 w-80 space-y-2">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`flex items-start justify-between gap-2 rounded-md border bg-panel py-2 pr-1 pl-3 shadow-lg ${toast.tone === 'error' ? 'border-critical' : 'border-line-strong'}`}
        >
          <p className="py-1">{toast.text}</p>
          <IconButton label="Descartar aviso" onClick={() => dismiss(toast.id)}>
            <X size={15} />
          </IconButton>
        </div>
      ))}
    </div>
  )
}

/** Field errors keyed by name, for forms. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {}
  if (error.fields.length)
    return Object.fromEntries(error.fields.map((item) => [item.field, 'Revisa este dato.']))
  const field = (error.details as { field?: string } | null)?.field
  return field ? { [field]: error.message } : {}
}

export interface MenuItem {
  label: string
  onSelect: () => void
}

export function useContextMenu() {
  const [menu, setMenu] = useState<{ x: number; y: number; items: MenuItem[] } | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!menu) return
    ref.current?.querySelector('button')?.focus()
    const close = () => setMenu(null)
    const onPointer = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) close()
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' || event.key === 'Tab') close()
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
      event.preventDefault()
      const buttons = [...(ref.current?.querySelectorAll('button') ?? [])]
      const current = buttons.indexOf(document.activeElement as HTMLButtonElement)
      const next = current + (event.key === 'ArrowDown' ? 1 : -1)
      buttons[(next + buttons.length) % buttons.length]?.focus()
    }
    window.addEventListener('pointerdown', onPointer)
    window.addEventListener('keydown', onKey)
    window.addEventListener('scroll', close, true)
    return () => {
      window.removeEventListener('pointerdown', onPointer)
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('scroll', close, true)
    }
  }, [menu])
  const element = menu && (
    <div
      ref={ref}
      role="menu"
      style={{ left: Math.min(menu.x, innerWidth - 230), top: Math.min(menu.y, innerHeight - 180) }}
      className="fixed z-40 w-56 rounded-md border border-line-strong bg-panel py-1 shadow-lg"
    >
      {menu.items.map((item) => (
        <button
          key={item.label}
          type="button"
          role="menuitem"
          className="block w-full px-3 py-1.5 text-left hover:bg-accent-soft focus:bg-accent-soft"
          onClick={() => {
            setMenu(null)
            item.onSelect()
          }}
        >
          {item.label}
        </button>
      ))}
    </div>
  )
  const open = (event: React.MouseEvent, items: MenuItem[]) => {
    event.preventDefault()
    setMenu({ x: event.clientX, y: event.clientY, items })
  }
  return { element, open }
}
