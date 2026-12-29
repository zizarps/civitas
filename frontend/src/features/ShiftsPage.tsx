import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Plus, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { api, ApiError } from '../api/client'
import { useSession } from '../api/session'
import type { Shift, ShiftInput, Staff } from '../api/types'
import {
  Button,
  Dialog,
  Empty,
  ErrorNote,
  Field,
  fieldErrors,
  IconButton,
  Skeletons,
} from '../components/ui'
import { addDays, dayKey, formatTime, mondayOf, toLocalInput, zonedToUtc } from '../lib/time'
import { useLive } from '../stores'
import { useResources, useSectors } from './incidents/queries'

const TURNS = [
  { label: 'Mañana', start: '07:00', end: '15:00' },
  { label: 'Tarde', start: '15:00', end: '23:00' },
  { label: 'Noche', start: '23:00', end: '07:00' },
]

interface Draft {
  id?: string
  staff_id: string
  resource_id: string
  sector_id: string
  starts: string
  ends: string
  notes: string
}

function ShiftDialog({
  initial,
  staff,
  onClose,
}: {
  initial: Draft
  staff: Staff[]
  onClose: () => void
}) {
  const { timeZone } = useSession()
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  const resources = useResources()
  const sectors = useSectors()
  const [draft, setDraft] = useState(initial)
  const [confirming, setConfirming] = useState(false)
  const set = (changes: Partial<Draft>) => setDraft({ ...draft, ...changes })
  const done = (message: string) => ({
    onSuccess: () => {
      toast(message)
      void client.invalidateQueries({ queryKey: ['shifts'] })
      void client.invalidateQueries({ queryKey: ['overview'] })
      onClose()
    },
  })
  const save = useMutation({
    mutationFn: () => {
      const body: ShiftInput = {
        staff_id: draft.staff_id,
        resource_id: draft.resource_id || null,
        sector_id: draft.sector_id || null,
        starts_at: zonedToUtc(draft.starts, timeZone).toISOString(),
        ends_at: zonedToUtc(draft.ends, timeZone).toISOString(),
        notes: draft.notes || null,
      }
      return draft.id
        ? api(`/shifts/${draft.id}`, { method: 'PUT', body })
        : api('/shifts', { method: 'POST', body })
    },
    ...done(draft.id ? 'Turno actualizado' : 'Turno creado'),
  })
  const remove = useMutation({
    mutationFn: () => api(`/shifts/${draft.id}`, { method: 'DELETE' }),
    ...done('Turno eliminado'),
  })
  const conflict =
    save.error instanceof ApiError && save.error.code === 'shift_overlap'
      ? (save.error.details as { starts_at: string; ends_at: string } | null)
      : null
  const day = draft.starts.slice(0, 10)
  return (
    <Dialog
      title={draft.id ? 'Editar turno' : 'Crear turno'}
      onClose={onClose}
      footer={
        <>
          {draft.id && (
            <Button
              variant="danger"
              className="mr-auto"
              busy={remove.isPending}
              onClick={() => (confirming ? remove.mutate() : setConfirming(true))}
            >
              {confirming ? 'Confirmar eliminación' : 'Eliminar turno'}
            </Button>
          )}
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="shift-form" variant="primary" busy={save.isPending}>
            {draft.id ? 'Guardar cambios' : 'Crear turno'}
          </Button>
        </>
      }
    >
      <form
        id="shift-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate()
        }}
      >
        <Field label="Persona">
          <select
            className="field"
            required
            value={draft.staff_id}
            onChange={(event) => set({ staff_id: event.target.value })}
          >
            <option value="">Selecciona una persona</option>
            {staff.map((item) => (
              <option key={item.id} value={item.id} disabled={!item.is_available}>
                {item.full_name}
                {item.is_available ? '' : ' (no disponible)'}
              </option>
            ))}
          </select>
        </Field>
        <div className="flex gap-1.5" role="group" aria-label="Horarios habituales">
          {TURNS.map((turn) => (
            <Button
              key={turn.label}
              onClick={() =>
                set({
                  starts: `${day}T${turn.start}`,
                  ends: `${turn.end < turn.start ? addDays(day, 1) : day}T${turn.end}`,
                })
              }
            >
              {turn.label}
            </Button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Inicio">
            <input
              className="field"
              type="datetime-local"
              required
              value={draft.starts}
              onChange={(event) => set({ starts: event.target.value })}
            />
          </Field>
          <Field label="Término">
            <input
              className="field"
              type="datetime-local"
              required
              min={draft.starts}
              value={draft.ends}
              onChange={(event) => set({ ends: event.target.value })}
            />
          </Field>
          <Field label="Unidad">
            <select
              className="field"
              value={draft.resource_id}
              onChange={(event) => set({ resource_id: event.target.value })}
            >
              <option value="">Sin unidad</option>
              {resources.data?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code}, {item.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Sector">
            <select
              className="field"
              value={draft.sector_id}
              onChange={(event) => set({ sector_id: event.target.value })}
            >
              <option value="">Sin sector fijo</option>
              {sectors.data?.features.map((item) => (
                <option key={item.id} value={item.id}>
                  {String(item.properties.name)}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <Field label="Novedades">
          <textarea
            className="field"
            rows={2}
            value={draft.notes}
            onChange={(event) => set({ notes: event.target.value })}
          />
        </Field>
        <ErrorNote error={save.error ?? remove.error} />
        {conflict && (
          <p>
            Turno existente: {formatTime(conflict.starts_at, timeZone)} a{' '}
            {formatTime(conflict.ends_at, timeZone)}.
          </p>
        )}
      </form>
    </Dialog>
  )
}

function StaffDialog({ staff, onClose }: { staff?: Staff; onClose: () => void }) {
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  const [name, setName] = useState(staff?.full_name ?? '')
  const [position, setPosition] = useState(staff?.position ?? '')
  const [badge, setBadge] = useState(staff?.badge ?? '')
  const [available, setAvailable] = useState(staff?.is_available ?? true)
  const save = useMutation({
    mutationFn: () =>
      staff
        ? api(`/staff/${staff.id}`, {
            method: 'PATCH',
            body: { full_name: name, position, is_available: available },
          })
        : api('/staff', { method: 'POST', body: { full_name: name, position, badge } }),
    onSuccess: () => {
      toast(staff ? 'Ficha actualizada' : 'Persona agregada')
      void client.invalidateQueries({ queryKey: ['staff'] })
      onClose()
    },
  })
  const errors = fieldErrors(save.error)
  return (
    <Dialog
      title={staff ? 'Editar persona' : 'Agregar persona'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="staff-form" variant="primary" busy={save.isPending}>
            {staff ? 'Guardar cambios' : 'Agregar persona'}
          </Button>
        </>
      }
    >
      <form
        id="staff-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate()
        }}
      >
        <Field label="Nombre completo" error={errors.full_name}>
          <input
            className="field"
            required
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Cargo" error={errors.position}>
            <input
              className="field"
              required
              value={position}
              onChange={(event) => setPosition(event.target.value)}
            />
          </Field>
          <Field label="Credencial" error={errors.badge}>
            <input
              className="field"
              required
              disabled={!!staff}
              value={badge}
              onChange={(event) => setBadge(event.target.value)}
            />
          </Field>
        </div>
        {staff && (
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="accent-accent"
              checked={available}
              onChange={(event) => setAvailable(event.target.checked)}
            />
            Disponible para nuevos turnos
          </label>
        )}
        <ErrorNote error={save.error} />
      </form>
    </Dialog>
  )
}

export default function ShiftsPage() {
  const { can, timeZone } = useSession()
  const today = dayKey(new Date(), timeZone)
  const [monday, setMonday] = useState(() => mondayOf(today))
  const [position, setPosition] = useState('')
  const [draft, setDraft] = useState<Draft | null>(null)
  const [person, setPerson] = useState<{ staff?: Staff } | null>(null)
  const manages = can('shifts.manage')
  const days = Array.from({ length: 7 }, (_, index) => addDays(monday, index))
  const range = {
    date_from: zonedToUtc(`${monday}T00:00`, timeZone).toISOString(),
    date_to: zonedToUtc(`${addDays(monday, 7)}T00:00`, timeZone).toISOString(),
  }
  const staff = useQuery({ queryKey: ['staff'], queryFn: () => api<Staff[]>('/staff') })
  const shifts = useQuery({
    queryKey: ['shifts', monday],
    queryFn: () => api<Shift[]>('/shifts', { params: range }),
    placeholderData: (previous) => previous,
  })
  const people = (staff.data ?? []).filter((item) => !position || item.position === position)
  const positions = [...new Set(staff.data?.map((item) => item.position))].sort()
  const visible = (shifts.data ?? []).filter((item) => people.some((p) => p.id === item.staff.id))
  const byCell = Map.groupBy(
    visible,
    (item) => `${item.staff.id}|${dayKey(item.starts_at, timeZone)}`,
  )
  const newDraft = (day: string, staffId = ''): Draft => ({
    staff_id: staffId,
    resource_id: '',
    sector_id: '',
    starts: `${day}T07:00`,
    ends: `${day}T15:00`,
    notes: '',
  })
  const edit = (shift: Shift) =>
    setDraft({
      id: shift.id,
      staff_id: shift.staff.id,
      resource_id: shift.resource?.id ?? '',
      sector_id: shift.sector?.id ?? '',
      starts: toLocalInput(shift.starts_at, timeZone),
      ends: toLocalInput(shift.ends_at, timeZone),
      notes: shift.notes ?? '',
    })
  /** People working halfway through a turn. */
  const coverage = (day: string, turn: (typeof TURNS)[number]) => {
    const middle = zonedToUtc(`${day}T${turn.start}`, timeZone).getTime() + 4 * 3_600_000
    return new Set(
      visible
        .filter((item) => Date.parse(item.starts_at) <= middle && Date.parse(item.ends_at) > middle)
        .map((item) => item.staff.id),
    ).size
  }
  const dayName = (day: string) =>
    new Intl.DateTimeFormat('es-CL', { timeZone: 'UTC', weekday: 'short', day: 'numeric' }).format(
      new Date(`${day}T12:00:00Z`),
    )
  const month = new Intl.DateTimeFormat('es-CL', {
    timeZone: 'UTC',
    month: 'long',
    year: 'numeric',
  }).format(new Date(`${days[3]}T12:00:00Z`))

  return (
    <div className="flex h-full flex-col bg-panel">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
        <h1 className="mr-2 text-lg font-semibold">Turnos</h1>
        <div className="flex rounded-md border border-line-strong">
          <IconButton label="Semana anterior" onClick={() => setMonday(addDays(monday, -7))}>
            <ChevronLeft size={17} />
          </IconButton>
          <IconButton label="Semana siguiente" onClick={() => setMonday(addDays(monday, 7))}>
            <ChevronRight size={17} />
          </IconButton>
        </div>
        <Button disabled={monday === mondayOf(today)} onClick={() => setMonday(mondayOf(today))}>
          Esta semana
        </Button>
        <p className="font-medium first-letter:uppercase">{month}</p>
        <select
          className="field ml-auto w-auto"
          aria-label="Cargo"
          value={position}
          onChange={(event) => setPosition(event.target.value)}
        >
          <option value="">Todos los cargos</option>
          {positions.map((item) => (
            <option key={item}>{item}</option>
          ))}
        </select>
        {manages && (
          <>
            <Button onClick={() => setPerson({})}>
              <UserPlus size={16} aria-hidden /> Agregar persona
            </Button>
            <Button variant="primary" onClick={() => setDraft(newDraft(today))}>
              <Plus size={16} aria-hidden /> Crear turno
            </Button>
          </>
        )}
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {(staff.isPending || shifts.isPending) && <Skeletons rows={9} />}
        {(staff.isError || shifts.isError) && (
          <div className="p-4">
            <ErrorNote
              error={staff.error ?? shifts.error}
              onRetry={() => void Promise.all([staff.refetch(), shifts.refetch()])}
            />
          </div>
        )}
        {staff.data?.length === 0 && (
          <Empty title="Aún no hay personal registrado">
            {manages && 'Agrega a la primera persona para planificar sus turnos.'}
          </Empty>
        )}
        {people.length > 0 && shifts.data && (
          <table className="w-full min-w-[960px] table-fixed border-collapse">
            <thead>
              <tr>
                <th className="sticky top-0 left-0 z-20 w-52 max-md:w-32 border-r border-b border-line-strong bg-panel px-3 py-2 text-left font-medium text-muted">
                  Persona
                </th>
                {days.map((day) => (
                  <th
                    key={day}
                    aria-current={day === today ? 'date' : undefined}
                    className="sticky top-0 z-10 border-b border-line-strong bg-panel px-2 py-2 text-left font-medium text-muted aria-[current=date]:font-bold aria-[current=date]:text-accent"
                  >
                    {dayName(day)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {people.map((item) => (
                <tr key={item.id}>
                  <th className="sticky left-0 z-10 border-r border-b border-line bg-panel px-3 py-1.5 text-left font-normal">
                    {manages ? (
                      <button
                        type="button"
                        className="text-left font-medium hover:underline"
                        onClick={() => setPerson({ staff: item })}
                      >
                        {item.full_name}
                      </button>
                    ) : (
                      <span className="font-medium">{item.full_name}</span>
                    )}
                    <span className="block text-[13px] text-muted">
                      {item.is_available ? item.position : 'No disponible'}
                    </span>
                  </th>
                  {days.map((day) => {
                    const cell = byCell.get(`${item.id}|${day}`) ?? []
                    return (
                      <td
                        key={day}
                        className={`h-14 border-r border-b border-line p-1 align-top ${day === today ? 'bg-raised' : ''}`}
                      >
                        {cell.map((shift) => {
                          const text = `${formatTime(shift.starts_at, timeZone)} a ${formatTime(shift.ends_at, timeZone)}`
                          const night =
                            dayKey(shift.starts_at, timeZone) !== dayKey(shift.ends_at, timeZone)
                          const content = (
                            <>
                              <span className="block font-medium whitespace-nowrap">{text}</span>
                              <span className="block truncate text-[13px] text-muted">
                                {[shift.resource?.code, shift.sector?.name]
                                  .filter(Boolean)
                                  .join(', ') || 'Sin unidad'}
                              </span>
                            </>
                          )
                          const style = `block w-full rounded-sm border-l-3 px-1.5 py-0.5 text-left ${night ? 'border-ink bg-line' : 'border-accent bg-accent-soft'}`
                          return manages ? (
                            <button
                              key={shift.id}
                              type="button"
                              className={`${style} hover:brightness-110`}
                              onClick={() => edit(shift)}
                            >
                              <span className="sr-only">Editar turno de {item.full_name}, </span>
                              {content}
                            </button>
                          ) : (
                            <div key={shift.id} className={style}>
                              {content}
                            </div>
                          )
                        })}
                        {manages && cell.length === 0 && item.is_available && (
                          <button
                            type="button"
                            aria-label={`Crear turno para ${item.full_name} el ${dayName(day)}`}
                            className="flex size-full items-center justify-center rounded-sm text-muted opacity-0 hover:bg-raised hover:opacity-100 focus-visible:opacity-100"
                            onClick={() => setDraft(newDraft(day, item.id))}
                          >
                            <Plus size={16} aria-hidden />
                          </button>
                        )}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th className="sticky bottom-0 left-0 z-20 border-r shadow-[0_-1px_0_var(--line-strong)] border-line-strong bg-panel px-3 py-2 text-left font-medium">
                  Dotación
                </th>
                {days.map((day) => (
                  <td
                    key={day}
                    className="sticky bottom-0 z-10 shadow-[0_-1px_0_var(--line-strong)] bg-panel px-2 py-1.5"
                  >
                    <dl className="grid grid-cols-[auto_1fr] gap-x-2 text-[13px]">
                      {TURNS.map((turn) => {
                        const count = coverage(day, turn)
                        return (
                          <div key={turn.label} className="contents">
                            <dt className="text-muted">{turn.label}</dt>
                            <dd className={count === 0 ? 'font-semibold text-critical' : ''}>
                              {count === 0 ? 'Sin dotación' : count}
                            </dd>
                          </div>
                        )
                      })}
                    </dl>
                  </td>
                ))}
              </tr>
            </tfoot>
          </table>
        )}
      </div>
      {draft && (
        <ShiftDialog initial={draft} staff={staff.data ?? []} onClose={() => setDraft(null)} />
      )}
      {person && <StaffDialog staff={person.staff} onClose={() => setPerson(null)} />}
    </div>
  )
}
