import { Pencil, X } from 'lucide-react'
import { useState } from 'react'
import { useSession } from '../../api/session'
import type { CommunityRequestDetail, RequestStatus } from '../../api/types'
import { Button, ErrorNote, Field, IconButton, Skeletons } from '../../components/ui'
import { describeRequestEvent, requestAction, requestKindLabel, topicLabel } from '../../lib/labels'
import { formatDateTime } from '../../lib/time'
import { CommitmentDialog, CommitmentItem } from './Commitments'
import { RequestForm } from './RequestForm'
import { DepartmentSelect, RequestStatusTag, useCommunity, useCommunityAction } from './shared'

function StatusActions({ request }: { request: CommunityRequestDetail }) {
  const [target, setTarget] = useState<RequestStatus | null>(null)
  const [department, setDepartment] = useState('')
  const [message, setMessage] = useState('')
  const change = useCommunityAction<RequestStatus>(
    (status) => ({
      path: `requests/${request.id}/status`,
      body: {
        status,
        version: request.version,
        message: message || null,
        department_id: status === 'referred' ? department || null : null,
      },
    }),
    `${request.code} actualizada`,
  )
  const closed = request.status === 'resolved' || request.status === 'rejected'
  const label = (status: RequestStatus) =>
    closed
      ? 'Reabrir'
      : status === 'referred' && request.department
        ? 'Derivar a otro departamento'
        : requestAction[status]
  const closing = target === 'resolved' || target === 'rejected'
  const finish = () => {
    setTarget(null)
    setMessage('')
    setDepartment('')
  }
  if (!request.allowed_statuses.length) return null
  if (target)
    return (
      <form
        className="space-y-2 rounded-md border border-line-strong p-3"
        onSubmit={(event) => {
          event.preventDefault()
          change.mutate(target, { onSuccess: finish })
        }}
      >
        {target === 'referred' && (
          <Field label="Departamento">
            <DepartmentSelect required value={department} onChange={setDepartment} />
          </Field>
        )}
        <Field label={closing ? 'Resultado' : 'Comentario'} hint={closing ? undefined : 'Opcional'}>
          <textarea
            className="field"
            rows={2}
            required={closing}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
        </Field>
        <ErrorNote error={change.error} />
        <div className="flex justify-end gap-2">
          <Button onClick={finish}>Volver</Button>
          <Button type="submit" variant="primary" busy={change.isPending}>
            {label(target)}
          </Button>
        </div>
      </form>
    )
  return (
    <div className="flex flex-wrap gap-1.5">
      {request.allowed_statuses.map((status) => (
        <Button key={status} onClick={() => setTarget(status)}>
          {label(status)}
        </Button>
      ))}
    </div>
  )
}

function Satisfaction({ request }: { request: CommunityRequestDetail }) {
  const { can } = useSession()
  const rate = useCommunityAction<number>(
    (score) => ({
      path: `requests/${request.id}/satisfaction`,
      method: 'PUT',
      body: { score, version: request.version },
    }),
    'Evaluación guardada',
  )
  if (!can('community.manage'))
    return <p>{request.satisfaction ? `${request.satisfaction} de 5` : 'Sin respuesta'}</p>
  return (
    <div>
      <div role="group" aria-label="Evaluación de 1 a 5" className="flex gap-1">
        {[1, 2, 3, 4, 5].map((score) => (
          <button
            key={score}
            type="button"
            aria-pressed={request.satisfaction === score}
            disabled={rate.isPending}
            className={`size-8 rounded-md border font-medium ${request.satisfaction === score ? 'border-accent bg-accent text-accent-ink' : 'border-line-strong hover:bg-raised'}`}
            onClick={() => rate.mutate(score)}
          >
            {score}
          </button>
        ))}
      </div>
      <p className="mt-1 text-[13px] text-muted">
        1 es muy disconforme y 5 muy conforme. Déjala vacía si no hubo respuesta.
      </p>
      <ErrorNote error={rate.error} />
    </div>
  )
}

export function RequestPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const { can, timeZone } = useSession()
  const query = useCommunity<CommunityRequestDetail>(`requests/${id}`)
  const [editing, setEditing] = useState(false)
  const [committing, setCommitting] = useState(false)
  const [note, setNote] = useState('')
  const addNote = useCommunityAction<undefined>(
    () => ({ path: `requests/${id}/notes`, body: { message: note } }),
    'Observación agregada',
  )
  const request = query.data
  const manages = can('community.manage')
  return (
    <article
      aria-label={request ? `Solicitud ${request.code}` : 'Solicitud'}
      className="flex h-full flex-col"
    >
      <header className="flex items-start border-b border-line py-2.5 pr-2 pl-4">
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-semibold">{request?.subject ?? 'Solicitud'}</h2>
          {request && (
            <p className="flex flex-wrap items-center gap-2">
              <span className="text-muted">{request.code}</span>
              <RequestStatusTag status={request.status} />
            </p>
          )}
        </div>
        {manages && request && request.status !== 'resolved' && request.status !== 'rejected' && (
          <IconButton label="Editar solicitud" onClick={() => setEditing(true)}>
            <Pencil size={16} />
          </IconButton>
        )}
        <IconButton label="Cerrar panel" onClick={onClose}>
          <X size={18} />
        </IconButton>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {query.isPending && <Skeletons rows={5} />}
        {query.isError && (
          <div className="p-4">
            <ErrorNote error={query.error} onRetry={() => void query.refetch()} />
          </div>
        )}
        {request && (
          <>
            <section className="space-y-3 border-b border-line px-4 py-3">
              <p className="whitespace-pre-wrap">{request.description}</p>
              <dl className="grid grid-cols-[7.5rem_1fr] gap-y-1.5 [&_dt]:text-muted">
                <dt>Tipo</dt>
                <dd>
                  {requestKindLabel[request.kind]}
                  {request.topic && `, ${topicLabel[request.topic].toLowerCase()}`}
                </dd>
                <dt>Dirección</dt>
                <dd>{request.address ?? 'Sin registrar'}</dd>
                <dt>Sector</dt>
                <dd>{request.sector?.name ?? 'Sin sector'}</dd>
                <dt>Organización</dt>
                <dd>{request.community_organization?.name ?? 'Ninguna'}</dd>
                <dt>Contacto</dt>
                <dd className="break-words">{request.contact ?? 'Sin registrar'}</dd>
                <dt>Departamento</dt>
                <dd>{request.department?.name ?? 'Sin derivar'}</dd>
                {request.resolution && (
                  <>
                    <dt>Resultado</dt>
                    <dd>{request.resolution}</dd>
                  </>
                )}
              </dl>
              <StatusActions key={request.version} request={request} />
            </section>
            {request.status === 'resolved' && (
              <section className="space-y-2 border-b border-line px-4 py-3">
                <h3 className="font-semibold">Satisfacción</h3>
                <Satisfaction request={request} />
              </section>
            )}
            <section className="border-b border-line px-4 py-3">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold">Compromisos</h3>
                {manages && <Button onClick={() => setCommitting(true)}>Agregar compromiso</Button>}
              </div>
              {request.commitments.length === 0 ? (
                <p className="mt-1 text-muted">Sin compromisos.</p>
              ) : (
                <ul className="mt-1 divide-y divide-line">
                  {request.commitments.map((item) => (
                    <CommitmentItem key={item.id} item={item} />
                  ))}
                </ul>
              )}
            </section>
            <section aria-label="Historial" className="px-4 py-3">
              <h3 className="font-semibold">Historial</h3>
              {manages && (
                <form
                  className="mt-2 mb-4 space-y-2"
                  onSubmit={(event) => {
                    event.preventDefault()
                    addNote.mutate(undefined, { onSuccess: () => setNote('') })
                  }}
                >
                  <textarea
                    className="field"
                    rows={2}
                    required
                    aria-label="Observación"
                    placeholder="Observación"
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                  />
                  <ErrorNote error={addNote.error} />
                  <div className="flex justify-end">
                    <Button type="submit" busy={addNote.isPending} disabled={!note.trim()}>
                      Agregar observación
                    </Button>
                  </div>
                </form>
              )}
              <ol className="mt-2 space-y-3">
                {request.timeline.map((event) => (
                  <li key={event.id}>
                    <p className="font-medium">{describeRequestEvent(event.kind, event.details)}</p>
                    {event.message && <p className="whitespace-pre-wrap">{event.message}</p>}
                    <p className="text-[13px] text-muted">
                      {formatDateTime(event.created_at, timeZone)}, {event.actor_name}
                    </p>
                  </li>
                ))}
              </ol>
            </section>
          </>
        )}
      </div>
      {editing && request && (
        <RequestForm
          request={request}
          onClose={() => setEditing(false)}
          onSaved={() => setEditing(false)}
        />
      )}
      {committing && (
        <CommitmentDialog source={{ request_id: id }} onClose={() => setCommitting(false)} />
      )}
    </article>
  )
}
