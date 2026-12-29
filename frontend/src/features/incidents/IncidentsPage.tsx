import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Download, Plus, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { api, API, query, type Params } from '../../api/client'
import { useSession } from '../../api/session'
import type { IncidentItem, IncidentStatus, Page, Priority } from '../../api/types'
import { PriorityTag, StatusTag } from '../../components/marks'
import { Splitter, usePanelWidth } from '../../components/Splitter'
import { Button, Empty, ErrorNote, Skeletons, useContextMenu } from '../../components/ui'
import { PRIORITIES, priorityLabel, STATUSES, statusLabel } from '../../lib/labels'
import { addDays, formatDateTime, zonedToUtc } from '../../lib/time'
import { copyText } from '../../stores'
import { IncidentForm } from './IncidentForm'
import { IncidentPanel } from './IncidentPanel'
import { useCategories, useAllSectors } from './queries'

const PAGE_SIZE = 25

export default function IncidentsPage() {
  const { can, timeZone } = useSession()
  const navigate = useNavigate()
  // Filters live in the address, so a view can be shared or reloaded.
  const [params, setParams] = useSearchParams()
  const get = (key: string) => params.get(key) ?? ''
  const set = (changes: Record<string, string>) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (!('pagina' in changes) && !('incidente' in changes) && !('nuevo' in changes))
          next.delete('pagina')
        for (const [key, value] of Object.entries(changes))
          if (value) next.set(key, value)
          else next.delete(key)
        return next
      },
      { replace: true },
    )
  const [text, setText] = useState(get('q'))
  const applied = get('q')
  useEffect(() => {
    if (text === applied) return
    const timer = setTimeout(() => set({ q: text }), 300)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only typing restarts the delay
  }, [text])

  const categories = useCategories()
  const sectors = useAllSectors()
  const menu = useContextMenu()
  const panel = usePanelWidth('incident', 420, 340, 640)
  const sort = get('orden') || '-reported_at'
  const page = Number(get('pagina')) || 1
  const selected = get('incidente')
  const filters: Params = {
    q: applied,
    status: get('estado') as IncidentStatus,
    priority: get('prioridad') as Priority,
    category_id: get('categoria'),
    sector_id: get('sector'),
    date_from: get('desde') && zonedToUtc(`${get('desde')}T00:00`, timeZone).toISOString(),
    date_to:
      get('hasta') && zonedToUtc(`${addDays(get('hasta'), 1)}T00:00`, timeZone).toISOString(),
    open_only: get('abiertos') === '1',
  }
  const list = useQuery({
    queryKey: ['incidents', filters, sort, page],
    queryFn: ({ signal }) =>
      api<Page<IncidentItem>>('/incidents', {
        params: { ...filters, sort, page, size: PAGE_SIZE },
        signal,
      }),
    placeholderData: (previous) => previous,
  })
  const total = list.data?.total ?? 0
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const hasFilters = Object.values(filters).some(Boolean)

  const heading = (key: string, label: string, className = '') => {
    const active = sort.replace('-', '') === key
    const descending = sort.startsWith('-')
    const Icon = descending ? ArrowDown : ArrowUp
    return (
      <th
        className={className}
        aria-sort={active ? (descending ? 'descending' : 'ascending') : undefined}
      >
        <button
          type="button"
          className="inline-flex items-center gap-1 hover:text-ink"
          onClick={() => set({ orden: active && descending ? key : `-${key}` })}
        >
          {label}
          {active && <Icon size={14} aria-hidden />}
        </button>
      </th>
    )
  }
  const filter = (key: string, label: string, options: [string, string][]) => (
    <select
      className="field w-auto max-w-44 max-md:w-full max-md:max-w-none"
      aria-label={label}
      value={get(key)}
      onChange={(event) => set({ [key]: event.target.value })}
    >
      <option value="">{label}</option>
      {options.map(([value, name]) => (
        <option key={value} value={value}>
          {name}
        </option>
      ))}
    </select>
  )

  return (
    <div className="flex h-full bg-panel">
      <section
        aria-label="Listado de incidentes"
        className={`@container min-w-0 flex-1 flex-col ${selected ? 'hidden lg:flex' : 'flex'}`}
      >
        <div className="flex items-center justify-between gap-3 px-4 pt-3">
          <h1 className="text-lg font-semibold">Incidentes</h1>
          <div className="flex gap-2">
            {can('incidents.export') && (
              <a
                href={`${API}/incidents/export.csv${query(filters)}`}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line-strong px-3 font-medium hover:bg-raised"
              >
                <Download size={15} aria-hidden />
                <span className="max-md:sr-only">Exportar CSV</span>
              </a>
            )}
            {can('incidents.create') && (
              <Button variant="primary" onClick={() => set({ nuevo: '1' })}>
                <Plus size={16} aria-hidden /> Registrar
                <span className="max-md:sr-only">incidente</span>
              </Button>
            )}
          </div>
        </div>
        <div className="filters items-center border-b border-line px-4 py-3">
          <label className="relative max-md:col-span-2">
            <span className="sr-only">Buscar por código, dirección o descripción</span>
            <Search size={15} className="absolute top-2 left-2 text-muted" aria-hidden />
            <input
              data-search
              type="search"
              className="field w-60 pl-7! max-md:w-full"
              placeholder="Código, dirección o texto"
              value={text}
              onChange={(event) => setText(event.target.value)}
            />
          </label>
          {filter(
            'estado',
            'Estado',
            STATUSES.map((item) => [item, statusLabel[item]]),
          )}
          {filter(
            'prioridad',
            'Prioridad',
            PRIORITIES.map((item) => [item, priorityLabel[item]]),
          )}
          {filter(
            'categoria',
            'Categoría',
            (categories.data ?? [])
              .filter((item) => !item.parent_id)
              .map((item) => [item.id, item.name]),
          )}
          {filter(
            'sector',
            'Sector',
            (sectors.data?.features ?? []).map((item) => [
              item.id,
              `${String(item.properties.name)}${item.properties.is_active ? '' : ' (archivado)'}`,
            ]),
          )}
          <label className="flex items-center gap-1.5 text-muted max-md:block">
            Desde
            <input
              type="date"
              className="field w-auto max-md:w-full"
              value={get('desde')}
              max={get('hasta')}
              onChange={(event) => set({ desde: event.target.value })}
            />
          </label>
          <label className="flex items-center gap-1.5 text-muted max-md:block">
            Hasta
            <input
              type="date"
              className="field w-auto max-md:w-full"
              value={get('hasta')}
              min={get('desde')}
              onChange={(event) => set({ hasta: event.target.value })}
            />
          </label>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              className="accent-accent"
              checked={get('abiertos') === '1'}
              onChange={(event) => set({ abiertos: event.target.checked ? '1' : '' })}
            />
            Solo abiertos
          </label>
          {hasFilters && (
            <Button
              variant="quiet"
              onClick={() => {
                setText('')
                setParams(selected ? { incidente: selected } : {}, { replace: true })
              }}
            >
              Quitar filtros
            </Button>
          )}
        </div>
        <div className="min-h-0 flex-1 overflow-auto">
          {list.isPending && <Skeletons rows={10} />}
          {list.isError && (
            <div className="p-4">
              <ErrorNote error={list.error} onRetry={() => void list.refetch()} />
            </div>
          )}
          {list.data && total === 0 && (
            <Empty
              title={hasFilters ? 'Ningún incidente coincide con los filtros' : 'Sin incidentes'}
            >
              {hasFilters
                ? 'Prueba con un periodo más amplio o quita algún filtro.'
                : can('incidents.create')
                  ? 'Registra el primero con el botón Registrar incidente.'
                  : 'Aquí aparecerán los incidentes que se asignen a tu unidad.'}
            </Empty>
          )}
          {list.data && total > 0 && (
            <table className={`grid-table ${list.isPlaceholderData ? 'opacity-60' : ''}`}>
              <thead>
                <tr>
                  {heading('priority', 'Prioridad')}
                  <th className="w-full">Incidente</th>
                  <th className="@max-5xl:hidden">Sector</th>
                  <th>Estado</th>
                  <th className="@max-4xl:hidden">Unidades</th>
                  {heading('code', 'Código', '@max-2xl:hidden')}
                  {heading('reported_at', 'Reportado', '@max-md:hidden')}
                </tr>
              </thead>
              <tbody>
                {list.data.items.map((item) => (
                  <tr
                    key={item.id}
                    aria-selected={item.id === selected}
                    className="cursor-pointer hover:bg-raised aria-selected:bg-accent-soft"
                    onClick={() => set({ incidente: item.id })}
                    onContextMenu={(event) =>
                      menu.open(event, [
                        { label: 'Abrir', onSelect: () => set({ incidente: item.id }) },
                        ...(can('operations.read')
                          ? [
                              {
                                label: 'Ver en el centro de operaciones',
                                onSelect: () => void navigate(`/operaciones?incidente=${item.id}`),
                              },
                            ]
                          : []),
                        {
                          label: 'Copiar código',
                          onSelect: () => void copyText(item.code),
                        },
                        {
                          label: 'Filtrar por esta categoría',
                          onSelect: () => set({ categoria: item.category.id }),
                        },
                      ])
                    }
                  >
                    <td>
                      <PriorityTag priority={item.priority} />
                    </td>
                    <td className="max-w-0">
                      <button
                        type="button"
                        className="block max-w-full truncate font-medium hover:underline"
                        onClick={(event) => {
                          event.stopPropagation()
                          set({ incidente: item.id })
                        }}
                      >
                        {item.subcategory?.name ?? item.category.name}
                      </button>
                      <p className="truncate text-[13px] text-muted">
                        {item.address ?? 'Sin dirección'}
                      </p>
                    </td>
                    <td className="whitespace-nowrap @max-5xl:hidden">{item.sector?.name}</td>
                    <td>
                      <StatusTag status={item.status} />
                    </td>
                    <td className="whitespace-nowrap @max-4xl:hidden">
                      {item.active_resources.join(', ')}
                    </td>
                    <td className="whitespace-nowrap text-muted @max-2xl:hidden">{item.code}</td>
                    <td className="whitespace-nowrap @max-md:hidden">
                      {formatDateTime(item.reported_at, timeZone)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {total > 0 && (
          <footer className="flex items-center justify-between border-t border-line px-4 py-2">
            <p className="text-muted" role="status">
              {(page - 1) * PAGE_SIZE + 1} a {Math.min(page * PAGE_SIZE, total)} de{' '}
              {total.toLocaleString('es-CL')}
            </p>
            <div className="flex gap-2">
              <Button disabled={page <= 1} onClick={() => set({ pagina: String(page - 1) })}>
                Anterior
              </Button>
              <Button disabled={page >= pages} onClick={() => set({ pagina: String(page + 1) })}>
                Siguiente
              </Button>
            </div>
          </footer>
        )}
      </section>
      {selected && (
        <>
          <Splitter label="Ancho del panel del incidente" panel={panel} side="right" />
          <aside style={panel.style} className="shrink-0 max-lg:w-full!">
            <IncidentPanel
              key={selected}
              id={selected}
              onClose={() => set({ incidente: '' })}
              onLocate={
                can('operations.read')
                  ? () => void navigate(`/operaciones?incidente=${selected}`)
                  : undefined
              }
            />
          </aside>
        </>
      )}
      {get('nuevo') && can('incidents.create') && (
        <IncidentForm
          onClose={() => set({ nuevo: '' })}
          onSaved={(saved) => set({ nuevo: '', incidente: saved.id })}
        />
      )}
      {menu.element}
    </div>
  )
}
