import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, X } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { useSession } from '../api/session'
import type { LogKind, Resource, ResourceKind, ResourceLog, ResourceStatus } from '../api/types'
import { ResourceStatusTag } from '../components/marks'
import { Splitter, usePanelWidth } from '../components/Splitter'
import {
  Button,
  Dialog,
  Empty,
  ErrorNote,
  Field,
  fieldErrors,
  IconButton,
  Skeletons,
  Tabs,
} from '../components/ui'
import { logKindLabel, resourceKindLabel } from '../lib/labels'
import { formatDateTime } from '../lib/time'
import { useLive } from '../stores'
import { useResources, useSectors } from './incidents/queries'

function useResourceAction<T, R = unknown>(
  request: (input: T) => { path: string; method: string; body: unknown },
  success: string,
) {
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  return useMutation({
    mutationFn: (input: T) => {
      const { path, method, body } = request(input)
      return api<R>(path, { method, body })
    },
    onSuccess: () => toast(success),
    onSettled: () =>
      Promise.all(
        ['resources', 'resource-logs', 'overview'].map((key) =>
          client.invalidateQueries({ queryKey: [key] }),
        ),
      ),
  })
}

function CreateDialog({ onClose }: { onClose: () => void }) {
  const sectors = useSectors()
  const [form, setForm] = useState({
    code: '',
    name: '',
    kind: 'vehicle' as ResourceKind,
    plate: '',
    sector_id: '',
    odometer_km: '0',
  })
  const set = (changes: Partial<typeof form>) => setForm({ ...form, ...changes })
  const create = useResourceAction<undefined>(
    () => ({
      path: '/resources',
      method: 'POST',
      body: {
        ...form,
        plate: form.plate || null,
        sector_id: form.sector_id || null,
        odometer_km: Number(form.odometer_km),
      },
    }),
    `${form.code} agregado`,
  )
  const errors = fieldErrors(create.error)
  return (
    <Dialog
      title="Agregar recurso"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="resource-form" variant="primary" busy={create.isPending}>
            Agregar recurso
          </Button>
        </>
      }
    >
      <form
        id="resource-form"
        className="grid grid-cols-2 gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          create.mutate(undefined, { onSuccess: onClose })
        }}
      >
        <Field label="Código" hint="Como se nombra por radio" error={errors.code}>
          <input
            className="field"
            required
            maxLength={12}
            value={form.code}
            onChange={(event) => set({ code: event.target.value })}
          />
        </Field>
        <Field label="Nombre" error={errors.name}>
          <input
            className="field"
            required
            value={form.name}
            onChange={(event) => set({ name: event.target.value })}
          />
        </Field>
        <Field label="Tipo">
          <select
            className="field"
            value={form.kind}
            onChange={(event) => set({ kind: event.target.value as ResourceKind })}
          >
            {Object.entries(resourceKindLabel).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Patente">
          <input
            className="field"
            disabled={form.kind === 'foot_team'}
            value={form.plate}
            onChange={(event) => set({ plate: event.target.value })}
          />
        </Field>
        <Field label="Sector">
          <select
            className="field"
            value={form.sector_id}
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
        <Field label="Kilometraje" error={errors.odometer_km}>
          <input
            className="field"
            type="number"
            min={0}
            required
            value={form.odometer_km}
            onChange={(event) => set({ odometer_km: event.target.value })}
          />
        </Field>
        <div className="col-span-2">
          <ErrorNote error={create.error} />
        </div>
      </form>
    </Dialog>
  )
}

const MANUAL: ResourceStatus[] = ['available', 'maintenance', 'out_of_service']
const MANUAL_ACTION: Partial<Record<ResourceStatus, string>> = {
  available: 'Dejar disponible',
  maintenance: 'Enviar a mantención',
  out_of_service: 'Dejar fuera de servicio',
}

function ResourcePanel({ resource, onClose }: { resource: Resource; onClose: () => void }) {
  const { can, timeZone } = useSession()
  const navigate = useNavigate()
  const sectors = useSectors()
  const [kind, setKind] = useState<Exclude<LogKind, 'status'>>('novelty')
  const [message, setMessage] = useState('')
  const [odometer, setOdometer] = useState('')
  const logs = useQuery({
    queryKey: ['resource-logs', resource.id],
    queryFn: () => api<ResourceLog[]>(`/resources/${resource.id}/logs`),
  })
  const update = useResourceAction<{ status?: ResourceStatus; sector_id?: string | null }>(
    (body) => ({ path: `/resources/${resource.id}`, method: 'PATCH', body }),
    `${resource.code} actualizado`,
  )
  const log = useResourceAction<undefined>(
    () => ({
      path: `/resources/${resource.id}/logs`,
      method: 'POST',
      body: { kind, message, odometer_km: odometer ? Number(odometer) : null },
    }),
    'Registro agregado',
  )
  const motorized = resource.kind !== 'foot_team'
  const busy = resource.status === 'assigned' || resource.status === 'on_scene'
  return (
    <article aria-label={`Recurso ${resource.code}`} className="flex h-full flex-col">
      <header className="flex items-start border-b border-line py-2.5 pr-2 pl-4">
        <div className="flex-1">
          <h2 className="text-lg font-semibold">
            {resource.code}, {resource.name}
          </h2>
          <ResourceStatusTag status={resource.status} />
        </div>
        <IconButton label="Cerrar panel" onClick={onClose}>
          <X size={18} />
        </IconButton>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <section className="space-y-3 border-b border-line px-4 py-3">
          <dl className="grid grid-cols-[7.5rem_1fr] items-center gap-y-1.5 [&_dt]:text-muted">
            <dt>Tipo</dt>
            <dd>{resourceKindLabel[resource.kind]}</dd>
            {motorized && (
              <>
                <dt>Patente</dt>
                <dd>{resource.plate ?? 'Sin registrar'}</dd>
                <dt>Kilometraje</dt>
                <dd>{resource.odometer_km.toLocaleString('es-CL')} km</dd>
              </>
            )}
            <dt>Sector</dt>
            <dd>
              {can('resources.manage') ? (
                <select
                  className="field"
                  aria-label="Sector asignado"
                  value={resource.sector?.id ?? ''}
                  disabled={update.isPending}
                  onChange={(event) => update.mutate({ sector_id: event.target.value || null })}
                >
                  <option value="">Sin sector fijo</option>
                  {sectors.data?.features.map((item) => (
                    <option key={item.id} value={item.id}>
                      {String(item.properties.name)}
                    </option>
                  ))}
                </select>
              ) : (
                (resource.sector?.name ?? 'Sin sector fijo')
              )}
            </dd>
          </dl>
          {resource.incident_id && (
            <Button onClick={() => void navigate(`/incidentes?incidente=${resource.incident_id}`)}>
              Abrir {resource.incident_code}
            </Button>
          )}
          {can('resources.manage') &&
            (busy ? (
              <p className="text-muted">
                Atiende un incidente. Para cambiar su estado, libérala desde ese incidente.
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {MANUAL.filter((status) => status !== resource.status).map((status) => (
                  <Button
                    key={status}
                    busy={update.isPending && update.variables.status === status}
                    onClick={() => update.mutate({ status })}
                  >
                    {MANUAL_ACTION[status]}
                  </Button>
                ))}
              </div>
            ))}
          <ErrorNote error={update.error} />
        </section>
        <section aria-label="Bitácora" className="px-4 py-3">
          <h3 className="font-semibold">Bitácora</h3>
          {can('resources.log') && (
            <form
              className="mt-2 mb-4 space-y-2"
              onSubmit={(event) => {
                event.preventDefault()
                log.mutate(undefined, {
                  onSuccess: () => {
                    setMessage('')
                    setOdometer('')
                  },
                })
              }}
            >
              <div className="flex gap-2">
                <select
                  className="field"
                  aria-label="Tipo de registro"
                  value={kind}
                  onChange={(event) => setKind(event.target.value as typeof kind)}
                >
                  {(['novelty', 'activity', 'odometer', 'maintenance'] as const)
                    .filter((item) => motorized || item === 'novelty' || item === 'activity')
                    .map((item) => (
                      <option key={item} value={item}>
                        {logKindLabel[item]}
                      </option>
                    ))}
                </select>
                {(kind === 'odometer' || kind === 'maintenance') && (
                  <input
                    className="field"
                    type="number"
                    min={resource.odometer_km}
                    aria-label="Kilometraje actual"
                    placeholder={`Desde ${resource.odometer_km} km`}
                    required={kind === 'odometer'}
                    value={odometer}
                    onChange={(event) => setOdometer(event.target.value)}
                  />
                )}
              </div>
              <textarea
                className="field"
                rows={2}
                required
                aria-label="Detalle del registro"
                placeholder="Detalle"
                value={message}
                onChange={(event) => setMessage(event.target.value)}
              />
              <ErrorNote error={log.error} />
              <div className="flex justify-end">
                <Button type="submit" busy={log.isPending} disabled={!message.trim()}>
                  Agregar a la bitácora
                </Button>
              </div>
            </form>
          )}
          {logs.isPending && <Skeletons rows={3} />}
          <ErrorNote error={logs.error} />
          {logs.data?.length === 0 && <p className="text-muted">Sin registros.</p>}
          <ul className="space-y-3">
            {logs.data?.map((item) => (
              <li key={item.id}>
                <p>
                  <strong className="font-medium">{logKindLabel[item.kind]}.</strong> {item.message}
                  {item.odometer_km !== null && ` (${item.odometer_km.toLocaleString('es-CL')} km)`}
                </p>
                <p className="text-[13px] text-muted">
                  {formatDateTime(item.created_at, timeZone)}, {item.actor_name}
                </p>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </article>
  )
}

type Filter = 'all' | 'available' | 'busy' | 'down'

const GROUPS: Record<Filter, (resource: Resource) => boolean> = {
  all: () => true,
  available: (item) => item.status === 'available',
  busy: (item) => item.status === 'assigned' || item.status === 'on_scene',
  down: (item) => item.status === 'maintenance' || item.status === 'out_of_service',
}

export default function ResourcesPage() {
  const { can } = useSession()
  const resources = useResources()
  const [filter, setFilter] = useState<Filter>('all')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const panel = usePanelWidth('resource', 400, 320, 600)
  const all = resources.data ?? []
  const shown = all.filter(GROUPS[filter])
  const selected = all.find((item) => item.id === selectedId)
  const tab = (id: Filter, label: string) => ({ id, label, count: all.filter(GROUPS[id]).length })
  return (
    <div className="flex h-full bg-panel">
      <section
        aria-label="Listado de recursos"
        className={`min-w-0 flex-1 flex-col ${selected ? 'hidden lg:flex' : 'flex'}`}
      >
        <div className="flex items-center justify-between px-4 pt-3 pb-1">
          <h1 className="text-lg font-semibold">Recursos</h1>
          {can('resources.manage') && (
            <Button variant="primary" onClick={() => setCreating(true)}>
              <Plus size={16} aria-hidden /> Agregar recurso
            </Button>
          )}
        </div>
        <Tabs
          label="Filtrar recursos"
          value={filter}
          onChange={setFilter}
          items={[
            tab('all', 'Todos'),
            tab('available', 'Disponibles'),
            tab('busy', 'En servicio'),
            tab('down', 'No operativos'),
          ]}
        />
        <div className="min-h-0 flex-1 overflow-auto">
          {resources.isPending && <Skeletons rows={8} />}
          {resources.isError && (
            <div className="p-4">
              <ErrorNote error={resources.error} onRetry={() => void resources.refetch()} />
            </div>
          )}
          {resources.data && shown.length === 0 && (
            <Empty title="Ningún recurso en este grupo">
              Elige otra pestaña para ver el resto.
            </Empty>
          )}
          {shown.length > 0 && (
            <table className="grid-table">
              <thead>
                <tr>
                  <th>Código</th>
                  <th>Nombre</th>
                  <th>Tipo</th>
                  <th>Estado</th>
                  <th>Sector</th>
                  <th className="text-right!">Kilometraje</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((item) => (
                  <tr
                    key={item.id}
                    aria-selected={item.id === selectedId}
                    className="cursor-pointer hover:bg-raised aria-selected:bg-accent-soft"
                    onClick={() => setSelectedId(item.id)}
                  >
                    <td>
                      <button type="button" className="font-semibold hover:underline">
                        {item.code}
                      </button>
                    </td>
                    <td>{item.name}</td>
                    <td>{resourceKindLabel[item.kind]}</td>
                    <td>
                      <ResourceStatusTag status={item.status} />
                      {item.incident_code && (
                        <span className="ml-2 text-muted">{item.incident_code}</span>
                      )}
                    </td>
                    <td>{item.sector?.name}</td>
                    <td className="text-right">
                      {item.kind !== 'foot_team' &&
                        `${item.odometer_km.toLocaleString('es-CL')} km`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
      {selected && (
        <>
          <Splitter label="Ancho del panel del recurso" panel={panel} side="right" />
          <aside style={panel.style} className="shrink-0 max-lg:w-full!">
            <ResourcePanel
              key={selected.id}
              resource={selected}
              onClose={() => setSelectedId(null)}
            />
          </aside>
        </>
      )}
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
    </div>
  )
}
