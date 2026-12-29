import { FileDown, FileText, LocateFixed, Paperclip, Pencil, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { API } from '../../api/client'
import { useSession } from '../../api/session'
import type { IncidentDetail, IncidentStatus } from '../../api/types'
import { PriorityTag, StatusTag } from '../../components/marks'
import { Button, Dialog, ErrorNote, Field, IconButton, Skeletons } from '../../components/ui'
import type { LngLat } from '../../lib/geo'
import { describeEvent, FINAL_STATUSES, sourceLabel, statusAction } from '../../lib/labels'
import { ago, formatDateTime } from '../../lib/time'
import { useNow } from '../../lib/useNow'
import { Dispatch } from './Dispatch'
import { IncidentForm } from './IncidentForm'
import { useIncident, useIncidentAction } from './queries'

function StatusDialog({
  incident,
  status,
  onClose,
}: {
  incident: IncidentDetail
  status: IncidentStatus
  onClose: () => void
}) {
  const [reason, setReason] = useState('')
  const change = useIncidentAction<undefined>(incident.id, () => ({
    path: `/incidents/${incident.id}/status`,
    body: { status, version: incident.version, reason },
  }))
  const closing = FINAL_STATUSES.includes(status)
  const busy = incident.assignments.filter((item) => !item.ended_at)
  const title = closing ? statusAction[status] : 'Reabrir incidente'
  return (
    <Dialog
      title={`${title}: ${incident.code}`}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Volver</Button>
          <Button type="submit" form="status-form" variant="primary" busy={change.isPending}>
            {title}
          </Button>
        </>
      }
    >
      <form
        id="status-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          change.mutate(undefined, { onSuccess: onClose })
        }}
      >
        {closing && busy.length > 0 && (
          <p className="rounded-md bg-raised p-3">
            Se liberará {busy.map((item) => item.resource.code).join(', ')}.
          </p>
        )}
        <Field label="Motivo" hint="Quedará en el historial del incidente.">
          <textarea
            className="field"
            rows={3}
            required
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
      </form>
    </Dialog>
  )
}

function Documentation({ incident }: { incident: IncidentDetail }) {
  const { can, timeZone } = useSession()
  const [message, setMessage] = useState('')
  const [kind, setKind] = useState<'note' | 'action'>('note')
  const file = useRef<HTMLInputElement>(null)
  const note = useIncidentAction<undefined>(incident.id, () => ({
    path: `/incidents/${incident.id}/notes`,
    body: { message, kind },
  }))
  const upload = useIncidentAction<File>(
    incident.id,
    (value) => {
      const body = new FormData()
      body.append('file', value)
      return { path: `/incidents/${incident.id}/attachments`, body }
    },
    'Archivo agregado',
  )
  const documents = can('incidents.update', 'dispatch.respond')
  return (
    <>
      <section aria-label="Archivos" className="border-b border-line px-4 py-3">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold">Archivos</h3>
          {documents && (
            <Button
              variant="quiet"
              busy={upload.isPending}
              onClick={() => file.current?.click()}
              title="PDF, PNG o JPEG de hasta 10 MB"
            >
              <Paperclip size={15} aria-hidden /> Agregar archivo
            </Button>
          )}
          <input
            ref={file}
            type="file"
            hidden
            aria-label="Archivo para agregar"
            accept="application/pdf,image/png,image/jpeg"
            onChange={(event) => {
              const selected = event.target.files?.[0]
              if (selected) upload.mutate(selected)
              event.target.value = ''
            }}
          />
        </div>
        {incident.attachments.length === 0 && <p className="text-muted">Sin archivos.</p>}
        <ul>
          {incident.attachments.map((item) => (
            <li key={item.id}>
              <a
                className="inline-flex items-center gap-1.5 text-accent hover:underline"
                href={`${API}/incidents/${incident.id}/attachments/${item.id}`}
              >
                <FileText size={15} aria-hidden />
                {item.filename}
              </a>{' '}
              <span className="text-muted">{Math.max(1, Math.round(item.size / 1024))} KB</span>
            </li>
          ))}
        </ul>
      </section>
      <section aria-label="Historial" className="px-4 py-3">
        <h3 className="font-semibold">Historial</h3>
        {documents && (
          <form
            className="mt-2 mb-4 space-y-2"
            onSubmit={(event) => {
              event.preventDefault()
              note.mutate(undefined, { onSuccess: () => setMessage('') })
            }}
          >
            <textarea
              className="field"
              rows={2}
              required
              aria-label="Texto de la observación"
              placeholder="Escribe una observación o una actuación realizada"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
            />
            <div className="flex justify-end gap-2">
              <select
                className="field w-auto"
                aria-label="Tipo de registro"
                value={kind}
                onChange={(event) => setKind(event.target.value as 'note' | 'action')}
              >
                <option value="note">Observación</option>
                <option value="action">Actuación</option>
              </select>
              <Button type="submit" busy={note.isPending} disabled={!message.trim()}>
                Agregar al historial
              </Button>
            </div>
          </form>
        )}
        <ol className="mt-2 border-l border-line-strong">
          {incident.timeline.map((entry) => (
            <li key={entry.id} className="relative pb-3 pl-4 last:pb-0">
              <span
                aria-hidden
                className="absolute top-1.5 -left-[4px] size-[7px] rounded-full bg-line-strong"
              />
              <p className="font-medium">{describeEvent(entry.kind, entry.details)}</p>
              {entry.message && <p className="whitespace-pre-wrap">{entry.message}</p>}
              <p className="text-[13px] text-muted">
                {formatDateTime(entry.created_at, timeZone)}, {entry.actor_name}
              </p>
            </li>
          ))}
        </ol>
      </section>
    </>
  )
}

export function IncidentPanel({
  id,
  onClose,
  onLocate,
}: {
  id: string
  onClose: () => void
  onLocate?: (position: LngLat) => void
}) {
  const { can, timeZone } = useSession()
  const now = useNow()
  const query = useIncident(id)
  const [editing, setEditing] = useState(false)
  const [closing, setClosing] = useState<IncidentStatus | null>(null)
  const change = useIncidentAction<IncidentStatus>(id, (status) => ({
    path: `/incidents/${id}/status`,
    body: { status, version: query.data?.version },
  }))
  if (query.isPending) return <Skeletons rows={6} />
  if (query.isError)
    return (
      <div className="space-y-3 p-4">
        <ErrorNote error={query.error} onRetry={() => void query.refetch()} />
        <Button onClick={onClose}>Cerrar panel</Button>
      </div>
    )
  const incident = query.data
  const isOpen = !FINAL_STATUSES.includes(incident.status)
  const needsReason = (status: IncidentStatus) => !isOpen || FINAL_STATUSES.includes(status)
  return (
    <article aria-label={`Incidente ${incident.code}`} className="flex h-full flex-col">
      <header className="border-b border-line py-2.5 pr-2 pl-4">
        <div className="flex items-start gap-1">
          <div className="min-w-0 flex-1">
            <h2 className="text-lg leading-tight font-semibold">
              {incident.subcategory?.name ?? incident.category.name}
            </h2>
            <p className="text-muted">{incident.address ?? 'Sin dirección de referencia'}</p>
          </div>
          {onLocate && (
            <IconButton
              label="Ver en el mapa"
              onClick={() => onLocate([incident.lng, incident.lat])}
            >
              <LocateFixed size={17} />
            </IconButton>
          )}
          {can('incidents.update') && isOpen && (
            <IconButton label="Editar incidente" onClick={() => setEditing(true)}>
              <Pencil size={16} />
            </IconButton>
          )}
          {can('incidents.export') && (
            <a
              className="inline-flex size-8 shrink-0 items-center justify-center rounded-md text-muted hover:bg-raised hover:text-ink"
              href={`${API}/incidents/${id}/report.pdf`}
              aria-label="Descargar ficha en PDF"
              title="Descargar ficha en PDF"
            >
              <FileDown size={17} aria-hidden />
            </a>
          )}
          <IconButton label="Cerrar panel" onClick={onClose}>
            <X size={18} />
          </IconButton>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <PriorityTag priority={incident.priority} />
          <StatusTag status={incident.status} />
          <span className="text-muted">{incident.code}</span>
        </div>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <section aria-label="Datos" className="border-b border-line px-4 py-3">
          <p className="whitespace-pre-wrap">{incident.description}</p>
          <dl className="mt-3 grid grid-cols-[7.5rem_1fr] gap-y-1 [&_dt]:text-muted">
            <dt>Reportado</dt>
            <dd>
              {formatDateTime(incident.reported_at, timeZone)}
              {isOpen && `, ${ago(incident.reported_at, now)}`}
            </dd>
            <dt>Categoría</dt>
            <dd>{incident.category.name}</dd>
            <dt>Origen</dt>
            <dd>{sourceLabel[incident.source]}</dd>
            <dt>Sector</dt>
            <dd>{incident.sector?.name ?? 'Fuera de los sectores'}</dd>
            <dt>Responsable</dt>
            <dd>{incident.assignee?.full_name ?? 'Sin responsable'}</dd>
            {incident.closed_at && (
              <>
                <dt>Cerrado</dt>
                <dd>
                  {formatDateTime(incident.closed_at, timeZone)}. {incident.closure_reason}
                </dd>
              </>
            )}
          </dl>
          {incident.allowed_statuses.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Cambiar estado">
              {incident.allowed_statuses.map((status) => (
                <Button
                  key={status}
                  busy={change.isPending && change.variables === status}
                  onClick={() => (needsReason(status) ? setClosing(status) : change.mutate(status))}
                >
                  {!isOpen && status === 'pending' ? 'Reabrir' : statusAction[status]}
                </Button>
              ))}
            </div>
          )}
        </section>
        <Dispatch incident={incident} isOpen={isOpen} />
        <Documentation incident={incident} />
      </div>
      {editing && (
        <IncidentForm
          incident={incident}
          onClose={() => setEditing(false)}
          onSaved={() => setEditing(false)}
        />
      )}
      {closing && (
        <StatusDialog incident={incident} status={closing} onClose={() => setClosing(null)} />
      )}
    </article>
  )
}
