import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { useSession } from '../api/session'
import type { Inbox, NotificationKind } from '../api/types'
import { Button, Empty, ErrorNote, Skeletons } from '../components/ui'
import { notificationKindLabel } from '../lib/labels'
import { formatDateTime } from '../lib/time'

function Preferences() {
  const client = useQueryClient()
  const key = ['notification-preferences']
  const preferences = useQuery({
    queryKey: key,
    queryFn: () => api<{ muted: NotificationKind[] }>('/notifications/preferences'),
  })
  const save = useMutation({
    mutationFn: (muted: NotificationKind[]) =>
      api('/notifications/preferences', { method: 'PUT', body: { muted } }),
    onSettled: () => client.invalidateQueries({ queryKey: key }),
  })
  const muted = save.isPending ? save.variables : (preferences.data?.muted ?? [])
  return (
    <fieldset className="border-t border-line p-3" disabled={!preferences.data}>
      <legend className="float-left mb-1 font-medium">Recibir avisos de</legend>
      {(Object.keys(notificationKindLabel) as NotificationKind[]).map((kind) => (
        <label key={kind} className="clear-both flex items-center gap-2 py-0.5">
          <input
            type="checkbox"
            className="accent-accent"
            checked={!muted.includes(kind)}
            onChange={(event) =>
              save.mutate(
                event.target.checked ? muted.filter((item) => item !== kind) : [...muted, kind],
              )
            }
          />
          {notificationKindLabel[kind]}
        </label>
      ))}
      <ErrorNote error={save.error} />
    </fieldset>
  )
}

export function Notifications() {
  const { timeZone } = useSession()
  const client = useQueryClient()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const inbox = useQuery({
    queryKey: ['notifications'],
    queryFn: () => api<Inbox>('/notifications', { params: { size: 20 } }),
  })
  const read = useMutation({
    mutationFn: (id?: string) =>
      api('/notifications/read', { method: 'POST', params: { notification_id: id } }),
    onSettled: () => client.invalidateQueries({ queryKey: ['notifications'] }),
  })
  useEffect(() => {
    if (!open) return
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && setOpen(false)
    window.addEventListener('pointerdown', onPointer)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('pointerdown', onPointer)
      window.removeEventListener('keydown', onKey)
    }
  }, [open])
  const unread = inbox.data?.unread ?? 0
  return (
    <div ref={root} className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-label={unread ? `Notificaciones, ${unread} sin leer` : 'Notificaciones'}
        title="Notificaciones"
        onClick={() => setOpen(!open)}
        className="inline-flex h-8 items-center gap-1 rounded-md px-1.5 text-muted hover:bg-raised hover:text-ink"
      >
        <Bell size={18} />
        {unread > 0 && (
          <span className="rounded-sm bg-accent px-1 text-[12px] font-semibold text-accent-ink">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>
      {open && (
        <section
          aria-label="Bandeja de notificaciones"
          className="absolute right-0 z-40 mt-1 flex max-h-[75vh] w-[22rem] flex-col rounded-lg border border-line-strong bg-panel shadow-xl max-md:fixed max-md:inset-x-2 max-md:top-12 max-md:w-auto"
        >
          <header className="flex items-center justify-between border-b border-line py-1.5 pr-1.5 pl-3">
            <h2 className="font-semibold">Notificaciones</h2>
            <Button variant="quiet" disabled={!unread} onClick={() => read.mutate(undefined)}>
              Marcar todo como leído
            </Button>
          </header>
          <div className="min-h-0 overflow-y-auto">
            {inbox.isPending && <Skeletons rows={3} />}
            {inbox.isError && <ErrorNote error={inbox.error} />}
            {inbox.data?.items.length === 0 && (
              <Empty title="Sin notificaciones">
                Aquí aparecerán los incidentes críticos y las asignaciones.
              </Empty>
            )}
            <ul>
              {inbox.data?.items.map((item) => (
                <li key={item.id} className="border-b border-line last:border-0">
                  <button
                    type="button"
                    className="block w-full px-3 py-2 text-left hover:bg-raised"
                    onClick={() => {
                      if (!item.read_at) read.mutate(item.id)
                      if (item.incident_id) navigate(`/incidentes?incidente=${item.incident_id}`)
                      setOpen(false)
                    }}
                  >
                    <span className={item.read_at ? 'text-muted' : 'font-semibold'}>
                      {item.title}
                    </span>
                    {item.body && <span className="block text-muted">{item.body}</span>}
                    <span className="block text-[13px] text-muted">
                      {formatDateTime(item.created_at, timeZone)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
          <Preferences />
        </section>
      )}
    </div>
  )
}
