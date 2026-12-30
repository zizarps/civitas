import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { useSession } from '../api/session'
import type { Inbox, NotificationKind, NotificationPreferences } from '../api/types'
import { Button, Empty, ErrorNote, Skeletons } from '../components/ui'
import { notificationKindLabel } from '../lib/labels'
import { formatDateTime } from '../lib/time'

function Preferences() {
  const { me } = useSession()
  const client = useQueryClient()
  const key = ['notification-preferences']
  const preferences = useQuery({
    queryKey: key,
    queryFn: () => api<NotificationPreferences>('/notifications/preferences'),
  })
  const save = useMutation({
    mutationFn: (body: { muted: NotificationKind[]; email: NotificationKind[] }) =>
      api('/notifications/preferences', { method: 'PUT', body }),
    onSettled: () => client.invalidateQueries({ queryKey: key }),
  })
  if (!preferences.data) return <ErrorNote error={preferences.error} />
  const { muted, email } = save.isPending ? save.variables : preferences.data
  const byEmail = preferences.data.email_available
  const toggle = (list: NotificationKind[], kind: NotificationKind) =>
    list.includes(kind) ? list.filter((item) => item !== kind) : [...list, kind]
  return (
    <div className="border-t border-line p-3">
      <table className="w-full">
        <thead>
          <tr>
            <th scope="col" className="pb-1 text-left font-medium">
              Recibir avisos de
            </th>
            <th scope="col" className={byEmail ? 'w-16 pb-1 font-normal text-muted' : 'sr-only'}>
              Aquí
            </th>
            {byEmail && (
              <th scope="col" className="w-16 pb-1 font-normal text-muted">
                Correo
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {(Object.keys(notificationKindLabel) as NotificationKind[]).map((kind) => {
            const label = notificationKindLabel[kind]
            const shown = !muted.includes(kind)
            return (
              <tr key={kind}>
                <th scope="row" className="py-0.5 text-left font-normal">
                  {label}
                </th>
                <td className="text-center">
                  <label className="block cursor-pointer py-1">
                    <input
                      type="checkbox"
                      className="accent-accent"
                      aria-label={`${label}, aquí`}
                      checked={shown}
                      onChange={() => save.mutate({ muted: toggle(muted, kind), email })}
                    />
                  </label>
                </td>
                {byEmail && (
                  <td className="text-center">
                    <label className="block cursor-pointer py-1">
                      <input
                        type="checkbox"
                        className="accent-accent"
                        aria-label={`${label}, por correo`}
                        disabled={!shown}
                        checked={shown && email.includes(kind)}
                        onChange={() => save.mutate({ muted, email: toggle(email, kind) })}
                      />
                    </label>
                  </td>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
      {byEmail && (
        <p className="mt-1 text-[13px] break-words text-muted">
          Los correos llegan a {me.email}. Solo se envían para los avisos que también recibes aquí.
        </p>
      )}
      <ErrorNote error={save.error} />
    </div>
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
