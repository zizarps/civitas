import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import { useSession } from '../../api/session'
import type { Assignment, Candidate, IncidentDetail } from '../../api/types'
import { Button, Dialog, ErrorNote, Field, Skeletons } from '../../components/ui'
import { formatDistance } from '../../lib/geo'
import { assignmentAction, assignmentLabel, resourceKindLabel } from '../../lib/labels'
import { formatTime } from '../../lib/time'
import { useIncidentAction } from './queries'

function CandidateDialog({
  incident,
  replacing,
  onClose,
}: {
  incident: IncidentDetail
  replacing?: Assignment
  onClose: () => void
}) {
  const [selected, setSelected] = useState('')
  const [notes, setNotes] = useState('')
  const candidates = useQuery({
    queryKey: ['candidates', incident.id],
    queryFn: () => api<Candidate[]>(`/incidents/${incident.id}/candidates`),
    staleTime: 0,
  })
  const chosen = candidates.data?.find((item) => item.id === selected)
  const send = useIncidentAction<undefined>(
    incident.id,
    () =>
      replacing
        ? {
            path: `/assignments/${replacing.id}/reassign`,
            body: { resource_id: selected, reason: notes },
          }
        : {
            path: `/incidents/${incident.id}/assignments`,
            body: { resource_id: selected, notes: notes || null },
          },
    chosen && `${chosen.code} asignada a ${incident.code}`,
  )
  const title = replacing ? `Reemplazar ${replacing.resource.code}` : 'Asignar unidad'
  return (
    <Dialog
      title={title}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Volver</Button>
          <Button
            type="submit"
            form="candidate-form"
            variant="primary"
            disabled={!chosen}
            busy={send.isPending}
          >
            {chosen ? `Asignar ${chosen.code}` : 'Asignar'}
          </Button>
        </>
      }
    >
      <form
        id="candidate-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          send.mutate(undefined, { onSuccess: onClose })
        }}
      >
        <p className="text-muted">Unidades disponibles, por distancia en línea recta.</p>
        {candidates.isPending && <Skeletons rows={3} />}
        <ErrorNote error={candidates.error} />
        {candidates.data?.length === 0 && (
          <p className="rounded-md bg-raised p-3">
            No hay unidades disponibles. Libera una desde el incidente que atiende o cambia su
            estado en Recursos.
          </p>
        )}
        <div className="max-h-64 overflow-y-auto rounded-md border border-line">
          {candidates.data?.map((item) => (
            <label
              key={item.id}
              className="flex cursor-pointer items-center gap-3 border-b border-line px-3 py-2 last:border-0 has-checked:bg-accent-soft"
            >
              <input
                type="radio"
                name="unit"
                className="accent-accent"
                checked={selected === item.id}
                onChange={() => setSelected(item.id)}
              />
              <span className="w-14 font-semibold">{item.code}</span>
              <span className="flex-1 text-muted">
                {resourceKindLabel[item.kind]}
                {item.sector && `, ${item.sector}`}
              </span>
              <span>{formatDistance(item.distance_m)}</span>
            </label>
          ))}
        </div>
        <Field label={replacing ? 'Motivo del cambio' : 'Instrucciones para la unidad'}>
          <textarea
            className="field"
            rows={2}
            required={!!replacing}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
          />
        </Field>
      </form>
    </Dialog>
  )
}

export function Dispatch({ incident, isOpen }: { incident: IncidentDetail; isOpen: boolean }) {
  const { can, timeZone } = useSession()
  const [dialog, setDialog] = useState<{ replacing?: Assignment } | null>(null)
  const progress = useIncidentAction<{ id: string; status: string }>(
    incident.id,
    ({ id, status }) => ({ path: `/assignments/${id}/progress`, body: { status } }),
  )
  const manages = can('dispatch.manage')
  const active = incident.assignments.filter((item) => !item.ended_at)
  const past = incident.assignments.filter((item) => item.ended_at)
  return (
    <section aria-label="Unidades" className="border-b border-line px-4 py-3">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold">Unidades</h3>
        {manages && isOpen && (
          <Button variant={active.length ? 'secondary' : 'primary'} onClick={() => setDialog({})}>
            {active.length ? 'Sumar unidad' : 'Asignar unidad'}
          </Button>
        )}
      </div>
      {active.length === 0 && (
        <p className="mt-1 text-muted">
          {isOpen ? 'Ninguna unidad está atendiendo este incidente.' : 'Sin unidades en curso.'}
        </p>
      )}
      {active.map((assignment) => {
        const next = assignmentAction[assignment.status]
        return (
          <div key={assignment.id} className="mt-2 rounded-md border border-line-strong p-2.5">
            <div className="flex items-baseline justify-between gap-2">
              <span>
                <strong>{assignment.resource.code}</strong> {assignment.resource.name}
              </span>
              <span className="text-accent">{assignmentLabel[assignment.status]}</span>
            </div>
            <p className="text-[13px] text-muted">
              Asignada por {assignment.assigned_by_name} a las{' '}
              {formatTime(assignment.created_at, timeZone)}
            </p>
            {assignment.notes && <p className="mt-1">{assignment.notes}</p>}
            <div className="mt-2 flex flex-wrap gap-1.5">
              {next && (manages || can('dispatch.respond')) && (
                <Button
                  busy={progress.isPending && progress.variables.id === assignment.id}
                  onClick={() => progress.mutate({ id: assignment.id, status: next[0] })}
                >
                  {next[1]}
                </Button>
              )}
              {manages && (
                <>
                  <Button variant="quiet" onClick={() => setDialog({ replacing: assignment })}>
                    Reemplazar
                  </Button>
                  <Button
                    variant="quiet"
                    onClick={() => progress.mutate({ id: assignment.id, status: 'released' })}
                  >
                    Liberar
                  </Button>
                </>
              )}
            </div>
          </div>
        )
      })}
      {past.length > 0 && (
        <details className="mt-2">
          <summary className="text-muted">Asignaciones anteriores ({past.length})</summary>
          <ul className="mt-1 space-y-0.5">
            {past.map((item) => (
              <li key={item.id}>
                {item.resource.code}, {assignmentLabel[item.status].toLowerCase()} a las{' '}
                {item.ended_at && formatTime(item.ended_at, timeZone)}
              </li>
            ))}
          </ul>
        </details>
      )}
      {dialog && (
        <CandidateDialog
          incident={incident}
          replacing={dialog.replacing}
          onClose={() => setDialog(null)}
        />
      )}
    </section>
  )
}
