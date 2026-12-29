import { useState } from 'react'
import { useSession } from '../../api/session'
import type { Meeting, MeetingInput } from '../../api/types'
import { Button, Dialog, Empty, ErrorNote, Field, Skeletons, Tabs } from '../../components/ui'
import { formatDateTime, toLocalInput, zonedToUtc } from '../../lib/time'
import { useNow } from '../../lib/useNow'
import { CommitmentDialog } from './Commitments'
import { SectorSelect } from '../SectorSelect'
import { OrganizationSelect, useCommunity, useCommunityAction } from './shared'

const KIND: Record<Meeting['kind'], string> = { meeting: 'Reunión', activity: 'Actividad' }

export function MeetingDialog({ meeting, onClose }: { meeting?: Meeting; onClose: () => void }) {
  const { timeZone } = useSession()
  const now = useNow()
  const [form, setForm] = useState({
    kind: meeting?.kind ?? ('meeting' as Meeting['kind']),
    title: meeting?.title ?? '',
    starts: meeting ? toLocalInput(meeting.starts_at, timeZone) : '',
    place: meeting?.place ?? '',
    sector: meeting?.sector?.id ?? '',
    organization: meeting?.community_organization?.id ?? '',
    attendance: meeting?.attendance?.toString() ?? '',
    minutes: meeting?.minutes ?? '',
    cancelled: meeting?.is_cancelled ?? false,
  })
  const set = (changes: Partial<typeof form>) => setForm({ ...form, ...changes })
  const held = form.starts !== '' && zonedToUtc(form.starts, timeZone).getTime() < now
  const save = useCommunityAction<undefined>(
    () => {
      const body: MeetingInput = {
        kind: form.kind,
        title: form.title,
        starts_at: zonedToUtc(form.starts, timeZone).toISOString(),
        place: form.place,
        sector_id: form.sector || null,
        community_organization_id: form.organization || null,
        attendance: held && form.attendance ? Number(form.attendance) : null,
        minutes: (held && form.minutes) || null,
        is_cancelled: form.cancelled,
      }
      return meeting
        ? { path: `meetings/${meeting.id}`, method: 'PUT', body }
        : { path: 'meetings', body }
    },
    meeting ? 'Reunión actualizada' : 'Reunión agendada',
  )
  return (
    <Dialog
      title={meeting ? 'Editar reunión o actividad' : 'Agendar reunión o actividad'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="meeting-form" variant="primary" busy={save.isPending}>
            {meeting ? 'Guardar cambios' : 'Agendar'}
          </Button>
        </>
      }
    >
      <form
        id="meeting-form"
        className="grid grid-cols-2 gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(undefined, { onSuccess: onClose })
        }}
      >
        <Field label="Tipo">
          <select
            className="field"
            value={form.kind}
            onChange={(event) => set({ kind: event.target.value as Meeting['kind'] })}
          >
            {Object.entries(KIND).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Fecha y hora">
          <input
            className="field"
            type="datetime-local"
            required
            value={form.starts}
            onChange={(event) => set({ starts: event.target.value })}
          />
        </Field>
        <div className="col-span-2">
          <Field label="Título">
            <input
              className="field"
              required
              maxLength={160}
              value={form.title}
              onChange={(event) => set({ title: event.target.value })}
            />
          </Field>
        </div>
        <Field label="Lugar">
          <input
            className="field"
            required
            maxLength={160}
            value={form.place}
            onChange={(event) => set({ place: event.target.value })}
          />
        </Field>
        <Field label="Sector">
          <SectorSelect value={form.sector} onChange={(sector) => set({ sector })} />
        </Field>
        <div className="col-span-2">
          <Field label="Organización">
            <OrganizationSelect
              value={form.organization}
              onChange={(organization) => set({ organization })}
            />
          </Field>
        </div>
        {held && (
          <>
            <div className="col-span-2">
              <Field label="Acta" hint="Resume los acuerdos. No anotes datos de los asistentes.">
                <textarea
                  className="field"
                  rows={4}
                  value={form.minutes}
                  onChange={(event) => set({ minutes: event.target.value })}
                />
              </Field>
            </div>
            <Field label="Cantidad de asistentes">
              <input
                className="field"
                type="number"
                min={0}
                value={form.attendance}
                onChange={(event) => set({ attendance: event.target.value })}
              />
            </Field>
          </>
        )}
        {meeting && (
          <label className="col-span-2 flex items-center gap-2">
            <input
              type="checkbox"
              className="accent-accent"
              checked={form.cancelled}
              onChange={(event) => set({ cancelled: event.target.checked })}
            />
            Se canceló
          </label>
        )}
        <div className="col-span-2">
          <ErrorNote error={save.error} />
        </div>
      </form>
    </Dialog>
  )
}

export function Meetings() {
  const { can, timeZone } = useSession()
  const [when, setWhen] = useState<'upcoming' | 'past'>('upcoming')
  const [editing, setEditing] = useState<Meeting | null>(null)
  const [source, setSource] = useState<Meeting | null>(null)
  const query = useCommunity<Meeting[]>('meetings', { when })
  return (
    <>
      <Tabs
        label="Filtrar reuniones"
        value={when}
        onChange={setWhen}
        items={[
          { id: 'upcoming', label: 'Próximas' },
          { id: 'past', label: 'Realizadas' },
        ]}
      />
      <div className="min-h-0 flex-1 overflow-auto px-4 pb-4">
        {query.isPending && <Skeletons rows={5} />}
        <ErrorNote error={query.error} onRetry={() => void query.refetch()} />
        {query.data?.length === 0 && (
          <Empty
            title={when === 'upcoming' ? 'No hay reuniones agendadas' : 'Sin reuniones previas'}
          />
        )}
        <ul className="max-w-4xl divide-y divide-line">
          {query.data?.map((item) => (
            <li key={item.id} className="flex flex-wrap items-start gap-x-6 gap-y-2 py-3">
              <p className="w-32 shrink-0 font-medium">
                <time dateTime={item.starts_at}>{formatDateTime(item.starts_at, timeZone)}</time>
              </p>
              <div className="min-w-60 flex-1">
                <h2 className={`font-semibold ${item.is_cancelled ? 'line-through' : ''}`}>
                  {item.title}
                </h2>
                <p className="text-muted">
                  {item.is_cancelled && <strong className="text-critical">Cancelada. </strong>}
                  {KIND[item.kind]} en {item.place}
                  {item.community_organization && `, con ${item.community_organization.name}`}
                </p>
                {item.minutes && <p className="mt-1 whitespace-pre-wrap">{item.minutes}</p>}
                {item.attendance !== null && (
                  <p className="mt-1 text-muted">{item.attendance} asistentes</p>
                )}
              </div>
              {can('community.manage') && (
                <div className="flex gap-1.5">
                  <Button onClick={() => setEditing(item)}>
                    {when === 'past' && !item.minutes ? 'Registrar acta' : 'Editar'}
                  </Button>
                  {when === 'past' && !item.is_cancelled && (
                    <Button onClick={() => setSource(item)}>Agregar compromiso</Button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
      {editing && <MeetingDialog meeting={editing} onClose={() => setEditing(null)} />}
      {source && (
        <CommitmentDialog source={{ meeting_id: source.id }} onClose={() => setSource(null)} />
      )}
    </>
  )
}
