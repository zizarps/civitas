import { useQuery } from '@tanstack/react-query'
import { ListChecks, Map as MapIcon, Plus, TriangleAlert } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { api } from '../../api/client'
import { useSession } from '../../api/session'
import type {
  Activity,
  FeatureCollection,
  IncidentItem,
  Overview,
  Page,
  Resource,
} from '../../api/types'
import { PriorityMark, ResourceStatusTag, StatusTag } from '../../components/marks'
import { Splitter, usePanelWidth } from '../../components/Splitter'
import {
  Button,
  Empty,
  ErrorNote,
  Skeletons,
  Tabs,
  useContextMenu,
  type MenuItem,
} from '../../components/ui'
import { boundsOf, type LngLat } from '../../lib/geo'
import {
  describeEvent,
  FINAL_STATUSES,
  resourceKindLabel,
  resourceStatusLabel,
} from '../../lib/labels'
import { elapsed, formatTime } from '../../lib/time'
import { useNow } from '../../lib/useNow'
import { MapView } from '../../map/MapView'
import { copyText, useLive, usePreferences } from '../../stores'
import { IncidentForm } from '../incidents/IncidentForm'
import { IncidentPanel } from '../incidents/IncidentPanel'
import {
  useCategories,
  useIncident,
  useMapIncidents,
  useResources,
  useSectors,
} from '../incidents/queries'
import { MapToolbar } from './MapToolbar'

function Figure({ value, label }: { value: number | string; label: string }) {
  return (
    <div className="flex items-baseline gap-1.5 whitespace-nowrap">
      <strong className="text-lg leading-none font-semibold">{value}</strong>
      <span className="text-muted">{label}</span>
    </div>
  )
}

function StatusStrip({
  overview,
  onAlerts,
  onCreate,
}: {
  overview?: Overview
  onAlerts: () => void
  onCreate?: () => void
}) {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => api<{ database: boolean; realtime: boolean }>('/operations/health'),
    refetchInterval: 30_000,
  })
  const healthy = !health.isError && health.data?.realtime !== false
  if (!overview) return <div className="skeleton m-2 h-7" />
  const units = Object.values(overview.resources).reduce((sum, count) => sum + count, 0)
  return (
    <section
      aria-label="Estado de la operación"
      className="flex shrink-0 items-center gap-x-6 gap-y-1 overflow-x-auto border-b border-line bg-panel px-4 py-1.5"
    >
      <Figure value={overview.open_incidents} label="abiertos" />
      <Figure value={overview.unassigned} label="sin unidad" />
      <div className="max-md:hidden">
        <Figure
          value={`${overview.resources.available ?? 0} de ${units}`}
          label="unidades disponibles"
        />
      </div>
      <div className="max-lg:hidden">
        <Figure value={overview.staff_on_duty} label="personas en turno" />
      </div>
      <div className="max-xl:hidden">
        <Figure value={overview.units_crewed} label="unidades con dotación" />
      </div>
      {!healthy && (
        <span className="whitespace-nowrap text-critical">
          Tiempo real degradado. Los datos se actualizan al recargar.
        </span>
      )}
      <div className="ml-auto flex items-center gap-2">
        {overview.alerts.length > 0 ? (
          <Button variant="danger" className="max-md:hidden" onClick={onAlerts}>
            <TriangleAlert size={15} aria-hidden />
            {overview.alerts.length === 1 ? '1 alerta' : `${overview.alerts.length} alertas`}
          </Button>
        ) : (
          <span className="whitespace-nowrap text-muted max-md:hidden">Sin alertas</span>
        )}
        {onCreate && (
          <Button variant="primary" onClick={onCreate}>
            <Plus size={16} aria-hidden /> Registrar
            <span className="max-md:sr-only">incidente</span>
          </Button>
        )}
      </div>
    </section>
  )
}

type QueueTab = 'waiting' | 'active' | 'alerts'

function Queue({
  tab,
  onTab,
  alerts,
  selected,
  onSelect,
  menuFor,
}: {
  tab: QueueTab
  onTab: (tab: QueueTab) => void
  alerts?: Overview['alerts']
  selected: string | null
  onSelect: (id: string) => void
  menuFor: (item: IncidentItem) => MenuItem[]
}) {
  const now = useNow()
  const menu = useContextMenu()
  const queue = useQuery({
    queryKey: ['incidents', 'queue'],
    queryFn: () =>
      api<Page<IncidentItem>>('/incidents', {
        params: { open_only: true, sort: 'priority', size: 100 },
      }),
  })
  const items = queue.data?.items ?? []
  const waiting = items.filter((item) => ['received', 'pending'].includes(item.status))
  const active = items.filter((item) => !waiting.includes(item))
  const count = (list: IncidentItem[]) => (queue.data ? list.length : undefined)
  const shown = tab === 'waiting' ? waiting : active
  return (
    <section aria-label="Cola de incidentes" className="flex h-full flex-col">
      <Tabs
        label="Cola"
        value={tab}
        onChange={onTab}
        items={[
          { id: 'waiting', label: 'Sin unidad', count: count(waiting) },
          { id: 'active', label: 'En curso', count: count(active) },
          { id: 'alerts', label: 'Alertas', count: alerts?.length },
        ]}
      />
      <div className="min-h-0 flex-1 overflow-y-auto">
        {queue.isPending && <Skeletons rows={7} className="h-14" />}
        {queue.isError && (
          <div className="p-3">
            <ErrorNote error={queue.error} onRetry={() => void queue.refetch()} />
          </div>
        )}
        {tab === 'alerts' ? (
          <>
            {alerts?.length === 0 && (
              <Empty title="Sin alertas">
                Aparecen cuando un incidente espera demasiado o una unidad no confirma.
              </Empty>
            )}
            <ul>
              {alerts?.map((alert) => (
                <li key={`${alert.kind}-${alert.incident_id}-${alert.resource_code}`}>
                  <button
                    type="button"
                    className="flex w-full gap-2.5 border-b border-line px-3 py-2 text-left hover:bg-raised"
                    onClick={() => onSelect(alert.incident_id)}
                  >
                    <span className="mt-1">
                      <PriorityMark priority={alert.priority} />
                    </span>
                    <span className="min-w-0">
                      <span className="block font-medium">
                        {alert.kind === 'waiting'
                          ? `Espera una unidad hace ${elapsed(alert.since, now)}`
                          : `${alert.resource_code} no confirma hace ${elapsed(alert.since, now)}`}
                      </span>
                      <span className="block truncate text-muted">
                        {alert.title}
                        {alert.address && `, ${alert.address}`}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <>
            {queue.data && shown.length === 0 && (
              <Empty title={tab === 'waiting' ? 'Nada en espera' : 'Nada en curso'}>
                {tab === 'waiting'
                  ? 'Todos los incidentes abiertos tienen una unidad.'
                  : 'Asigna una unidad desde la pestaña Sin unidad.'}
              </Empty>
            )}
            <ul>
              {shown.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    aria-current={item.id === selected}
                    className="flex w-full gap-2.5 border-b border-line px-3 py-2 text-left hover:bg-raised aria-[current=true]:bg-accent-soft"
                    onClick={() => onSelect(item.id)}
                    onContextMenu={(event) => menu.open(event, menuFor(item))}
                  >
                    <span className="mt-1">
                      <PriorityMark priority={item.priority} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex justify-between gap-2">
                        <span className="truncate font-medium">
                          {item.subcategory?.name ?? item.category.name}
                        </span>
                        <span className="shrink-0 text-muted">
                          {elapsed(item.reported_at, now)}
                        </span>
                      </span>
                      <span className="flex items-center justify-between gap-2">
                        <span className="truncate text-muted">{item.address ?? item.code}</span>
                        {item.active_resources.length > 0 ? (
                          <span className="shrink-0 font-medium text-accent">
                            {item.active_resources.join(', ')}
                          </span>
                        ) : (
                          item.status !== 'received' && <StatusTag status={item.status} />
                        )}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
      {menu.element}
    </section>
  )
}

function SidePanel({
  units,
  onUnit,
  onIncident,
}: {
  units?: Resource[]
  onUnit: (unit: Resource) => void
  onIncident: (id: string) => void
}) {
  const { timeZone } = useSession()
  const [tab, setTab] = useState<'activity' | 'units'>('activity')
  const activity = useQuery({
    queryKey: ['activity'],
    queryFn: () => api<Activity[]>('/operations/activity'),
  })
  return (
    <section aria-label="Actividad y unidades" className="flex h-full flex-col">
      <Tabs
        label="Panel lateral"
        value={tab}
        onChange={setTab}
        items={[
          { id: 'activity', label: 'Actividad' },
          { id: 'units', label: 'Unidades', count: units?.length },
        ]}
      />
      <div className="min-h-0 flex-1 overflow-y-auto">
        {tab === 'activity' ? (
          <>
            {activity.isPending && <Skeletons rows={8} />}
            <ErrorNote error={activity.error} />
            <ul>
              {activity.data?.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    className="grid w-full grid-cols-[3rem_1fr] border-b border-line px-3 py-1.5 text-left hover:bg-raised"
                    onClick={() => onIncident(item.incident_id)}
                  >
                    <span className="text-muted">{formatTime(item.created_at, timeZone)}</span>
                    <span className="min-w-0" title={item.incident_code}>
                      {item.kind === 'created' ? (
                        <>
                          <span className="font-medium">{item.title}</span>, nuevo
                        </>
                      ) : (
                        describeEvent(item.kind, item.details)
                      )}
                      <span className="block truncate text-[13px] text-muted">
                        {item.kind === 'created'
                          ? (item.address ?? item.incident_code)
                          : `${item.title}, ${item.address ?? item.incident_code}`}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <>
            {!units && <Skeletons rows={8} />}
            <ul>
              {units?.map((unit) => (
                <li key={unit.id}>
                  <button
                    type="button"
                    className="flex w-full items-center gap-3 border-b border-line px-3 py-2 text-left hover:bg-raised"
                    onClick={() => onUnit(unit)}
                  >
                    <span className="w-12 font-semibold">{unit.code}</span>
                    <span className="flex-1">
                      <ResourceStatusTag status={unit.status} />
                      <span className="block text-[13px] text-muted">
                        {unit.incident_code ?? resourceKindLabel[unit.kind]}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  )
}

export default function OperationsPage() {
  const { me, can } = useSession()
  const toast = useLive((state) => state.toast)
  const layers = usePreferences((state) => state.layers)
  const [params, setParams] = useSearchParams()
  const selected = params.get('incidente')
  const [tab, setTab] = useState<QueueTab>('waiting')
  const [creating, setCreating] = useState(false)
  const [category, setCategory] = useState('')
  const [days, setDays] = useState(90)
  const [measure, setMeasure] = useState<LngLat[] | null>(null)
  const [mapShown, setMapShown] = useState(false) // On phones, the queue and the map take turns.
  const [target, setTarget] = useState<{ position: LngLat; at: number } | null>(null)
  const left = usePanelWidth('queue', 320, 260, 480)
  const right = usePanelWidth('operations-side', 380, 300, 600)

  const overview = useQuery({
    queryKey: ['overview'],
    queryFn: () => api<Overview>('/operations/overview'),
    refetchInterval: 60_000, // Alerts depend on time passing, not only on events.
  })
  const incidents = useMapIncidents({ open_only: true, category_id: category })
  const categories = useCategories()
  const sectors = useSectors()
  const units = useResources()
  const places = useQuery({
    queryKey: ['places'],
    queryFn: () => api<FeatureCollection>('/geo/points-of-interest'),
    enabled: layers.places,
    staleTime: Infinity,
  })
  const density = useQuery({
    queryKey: ['density', days, category],
    queryFn: () =>
      api<FeatureCollection>('/geo/density', { params: { days, category_id: category } }),
    enabled: layers.density,
    staleTime: 300_000,
    placeholderData: (previous) => previous,
  })

  const goTo = (position: LngLat) => setTarget({ position, at: Date.now() })
  const select = (id: string | null) => {
    setTarget(null)
    setParams(id ? { incidente: id } : {}, { replace: true })
  }
  const locate = (position: LngLat) => {
    // On phones the panel would cover the whole map.
    if (matchMedia('(width < 48rem)').matches) select(null)
    goTo(position)
    setMapShown(true)
  }
  const bounds = useMemo(() => boundsOf(sectors.data?.features ?? []), [sectors.data])
  const { lng, lat, status } = useIncident(selected).data ?? {}
  // Follows the selection, also when it comes from a link or the map does not list it.
  const chosen = useMemo(
    () =>
      lng !== undefined && lat !== undefined ? { position: [lng, lat] as LngLat, at: 0 } : null,
    [lng, lat],
  )

  // The map lists open incidents only.
  const closedAt: LngLat | null =
    status && FINAL_STATUSES.includes(status) ? [lng as number, lat as number] : null

  return (
    <div className="flex h-full flex-col">
      <h1 className="sr-only">Centro de operaciones</h1>
      {overview.isError ? (
        <div className="p-2">
          <ErrorNote error={overview.error} onRetry={() => void overview.refetch()} />
        </div>
      ) : (
        <StatusStrip
          overview={overview.data}
          onAlerts={() => setTab('alerts')}
          onCreate={can('incidents.create') ? () => setCreating(true) : undefined}
        />
      )}
      <div className="relative flex min-h-0 flex-1">
        <div style={left.style} className="shrink-0 bg-panel max-xl:w-72! max-md:w-full!">
          <Queue
            tab={tab}
            onTab={setTab}
            alerts={overview.data?.alerts}
            selected={selected}
            onSelect={select}
            menuFor={(item) => [
              { label: 'Abrir', onSelect: () => select(item.id) },
              { label: 'Centrar en el mapa', onSelect: () => locate([item.lng, item.lat]) },
              {
                label: 'Copiar código',
                onSelect: () => void copyText(item.code),
              },
            ]}
          />
        </div>
        <Splitter label="Ancho de la cola" panel={left} side="left" from="xl" />
        <div
          className={`relative min-w-0 flex-1 max-md:absolute max-md:inset-0 ${mapShown ? '' : 'max-md:invisible'}`}
        >
          <MapToolbar
            categories={categories.data ?? []}
            category={category}
            onCategory={setCategory}
            days={days}
            onDays={setDays}
            measure={measure}
            onMeasure={setMeasure}
            onGo={(position, id) => {
              if (id) select(id)
              else goTo(position)
            }}
            truncated={incidents.data?.truncated ?? false}
          />
          <MapView
            label="Mapa de incidentes y unidades"
            center={[me.organization?.center_lng ?? 0, me.organization?.center_lat ?? 0]}
            zoom={me.organization?.zoom ?? 13}
            bounds={bounds}
            incidents={incidents.data}
            sectors={layers.sectors ? sectors.data : undefined}
            places={layers.places ? places.data : undefined}
            density={layers.density ? density.data : undefined}
            units={layers.units ? units.data : undefined}
            selectedId={selected}
            onSelectIncident={select}
            onSelectUnit={(id) => {
              const unit = units.data?.find((item) => item.id === id)
              if (unit?.incident_id) select(unit.incident_id)
              else if (unit)
                toast(`${unit.name}, ${resourceStatusLabel[unit.status].toLowerCase()}`)
            }}
            onPick={measure ? (position) => setMeasure([...measure, position]) : undefined}
            measure={measure ?? undefined}
            picked={closedAt}
            focus={target ?? chosen}
          />
        </div>
        <Splitter label="Ancho del panel lateral" panel={right} side="right" from="xl" />
        <div
          style={right.style}
          className={`shrink-0 bg-panel ${selected ? 'max-xl:absolute max-xl:inset-y-0 max-xl:right-0 max-xl:z-20 max-xl:w-96! max-xl:max-w-full max-xl:border-l max-xl:border-line-strong' : 'max-xl:hidden'}`}
        >
          {selected ? (
            <IncidentPanel
              key={selected}
              id={selected}
              onClose={() => select(null)}
              onLocate={locate}
            />
          ) : (
            <SidePanel
              units={units.data}
              onIncident={select}
              onUnit={(unit) => {
                if (unit.lng !== null && unit.lat !== null) goTo([unit.lng, unit.lat])
              }}
            />
          )}
        </div>
        {!selected && (
          <Button
            className="absolute bottom-16 left-1/2 z-10 h-10 -translate-x-1/2 bg-raised! px-4 shadow-lg md:hidden"
            onClick={() => setMapShown(!mapShown)}
          >
            {mapShown ? <ListChecks size={17} aria-hidden /> : <MapIcon size={17} aria-hidden />}
            {mapShown ? 'Ver la cola' : 'Ver el mapa'}
          </Button>
        )}
      </div>
      {creating && (
        <IncidentForm
          onClose={() => setCreating(false)}
          onSaved={(saved) => {
            setCreating(false)
            select(saved.id)
          }}
        />
      )}
    </div>
  )
}
