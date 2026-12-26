import { useState } from 'react'
import { useSession } from '../../api/session'
import type { Commitment } from '../../api/types'
import { Button, Dialog, Empty, ErrorNote, Field, Skeletons, Tabs } from '../../components/ui'
import { dayKey, formatDay } from '../../lib/time'
import { DepartmentSelect, useCommunity, useCommunityAction } from './shared'

export function CommitmentDialog({
  commitment,
  source = {},
  onClose,
}: {
  commitment?: Commitment
  source?: { meeting_id?: string; request_id?: string }
  onClose: () => void
}) {
  const [description, setDescription] = useState(commitment?.description ?? '')
  const [due, setDue] = useState(commitment?.due_on ?? '')
  const [department, setDepartment] = useState(commitment?.department.id ?? '')
  const save = useCommunityAction<undefined>(
    () => {
      const body = { description, due_on: due, department_id: department }
      return commitment
        ? { path: `commitments/${commitment.id}`, method: 'PATCH', body }
        : { path: 'commitments', body: { ...body, ...source } }
    },
    commitment ? 'Compromiso actualizado' : 'Compromiso agregado',
  )
  const label = commitment ? 'Guardar cambios' : 'Agregar compromiso'
  return (
    <Dialog
      title={commitment ? 'Editar compromiso' : 'Agregar compromiso'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="commitment-form" variant="primary" busy={save.isPending}>
            {label}
          </Button>
        </>
      }
    >
      <form
        id="commitment-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(undefined, { onSuccess: onClose })
        }}
      >
        <Field label="Qué se hará">
          <textarea
            className="field"
            rows={2}
            required
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Responsable">
            <DepartmentSelect required value={department} onChange={setDepartment} />
          </Field>
          <Field label="Fecha límite">
            <input
              className="field"
              type="date"
              required
              value={due}
              onChange={(event) => setDue(event.target.value)}
            />
          </Field>
        </div>
        <ErrorNote error={save.error} />
      </form>
    </Dialog>
  )
}

export function CommitmentItem({ item }: { item: Commitment }) {
  const { can, timeZone } = useSession()
  const [completing, setCompleting] = useState(false)
  const [editing, setEditing] = useState(false)
  const [note, setNote] = useState('')
  const update = useCommunityAction<boolean>(
    (completed) => ({
      path: `commitments/${item.id}`,
      method: 'PATCH',
      body: { completed, completion_note: note || null },
    }),
    'Compromiso actualizado',
  )
  const overdue = !item.completed_at && item.due_on < dayKey(new Date(), timeZone)
  const origin = item.meeting?.title ?? item.request?.code
  return (
    <li className="py-2.5">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1.5">
        <div className="min-w-48 flex-1">
          <p className="font-medium">{item.description}</p>
          <p className="text-muted">
            {item.department.name}
            {origin && `. Origen: ${origin}`}
          </p>
          <p className={overdue ? 'font-medium text-critical' : 'text-muted'}>
            {item.completed_at
              ? `Cumplido el ${formatDay(dayKey(item.completed_at, timeZone))}`
              : `${overdue ? 'Venció' : 'Vence'} el ${formatDay(item.due_on)}`}
          </p>
          {item.completion_note && <p>{item.completion_note}</p>}
        </div>
        {can('community.manage') && !completing && (
          <div className="flex gap-1.5">
            {item.completed_at ? (
              <Button busy={update.isPending} onClick={() => update.mutate(false)}>
                Reabrir
              </Button>
            ) : (
              <>
                <Button onClick={() => setEditing(true)}>Editar</Button>
                <Button onClick={() => setCompleting(true)}>Marcar cumplido</Button>
              </>
            )}
          </div>
        )}
      </div>
      {completing && (
        <form
          className="mt-2 flex flex-wrap gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            update.mutate(true, { onSuccess: () => setCompleting(false) })
          }}
        >
          <input
            className="field min-w-48 flex-1"
            aria-label="Cómo se cumplió"
            placeholder="Cómo se cumplió (opcional)"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <Button onClick={() => setCompleting(false)}>Volver</Button>
          <Button type="submit" variant="primary" busy={update.isPending}>
            Confirmar
          </Button>
        </form>
      )}
      <ErrorNote error={update.error} />
      {editing && <CommitmentDialog commitment={item} onClose={() => setEditing(false)} />}
    </li>
  )
}

export function Commitments() {
  const [state, setState] = useState<'pending' | 'completed'>('pending')
  const query = useCommunity<Commitment[]>('commitments', { state })
  return (
    <>
      <Tabs
        label="Filtrar compromisos"
        value={state}
        onChange={setState}
        items={[
          { id: 'pending', label: 'Pendientes' },
          { id: 'completed', label: 'Cumplidos' },
        ]}
      />
      <div className="min-h-0 flex-1 overflow-auto px-4 pb-4">
        {query.isPending && <Skeletons rows={5} />}
        <ErrorNote error={query.error} onRetry={() => void query.refetch()} />
        {query.data?.length === 0 && (
          <Empty
            title={state === 'pending' ? 'No hay compromisos pendientes' : 'Aún no hay cumplidos'}
          >
            Los compromisos se agregan desde una solicitud o una reunión.
          </Empty>
        )}
        <ul className="max-w-4xl divide-y divide-line">
          {query.data?.map((item) => (
            <CommitmentItem key={item.id} item={item} />
          ))}
        </ul>
      </div>
    </>
  )
}
