import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { useSession } from '../../api/session'
import type {
  CommunityRequest,
  CommunitySummary,
  InfrastructureTopic,
  Page,
  RecurringProblem,
} from '../../api/types'
import { Splitter, usePanelWidth } from '../../components/Splitter'
import { Button, Empty, ErrorNote, IconButton, Skeletons, Tabs } from '../../components/ui'
import { requestKindLabel, requestStatusLabel, topicLabel } from '../../lib/labels'
import { formatDateTime } from '../../lib/time'
import { Commitments } from './Commitments'
import { Directory, OrganizationDialog } from './Directory'
import { MeetingDialog, Meetings } from './Meetings'
import { RequestForm } from './RequestForm'
import { RequestPanel } from './RequestPanel'
import { SectorSelect } from '../SectorSelect'
import { DepartmentSelect, RequestStatusTag, useCommunity } from './shared'

const SIZE = 25
type View = 'solicitudes' | 'recurrentes' | 'reuniones' | 'compromisos' | 'organizaciones'

/** Filters live in the address, so a view can be shared or reloaded. */
function useAddress() {
  const [params, setParams] = useSearchParams()
  return {
    get: (key: string) => params.get(key) ?? '',
    set: (changes: Record<string, string | null>) =>
      setParams(
        (current) => {
          const next = new URLSearchParams(current)
          for (const [key, value] of Object.entries(changes))
            if (value) next.set(key, value)
            else next.delete(key)
          return next
        },
        { replace: true },
      ),
  }
}

type Address = ReturnType<typeof useAddress>

function Requests({ address }: { address: Address }) {
  const { timeZone } = useSession()
  const { get, set } = address
  const [text, setText] = useState(get('q'))
  const page = Number(get('pagina')) || 1
  const filter = (changes: Record<string, string>) => set({ ...changes, pagina: null })
  const status = get('estado')
  const query = useCommunity<Page<CommunityRequest>>('requests', {
    q: get('q'),
    status: status === 'abiertas' ? '' : status,
    open_only: status === 'abiertas',
    kind: get('tipo'),
    topic: get('tema'),
    sector_id: get('sector'),
    department_id: get('departamento'),
    page,
    size: SIZE,
  })
  const filtered = ['q', 'estado', 'tipo', 'tema', 'sector', 'departamento'].some(get)
  const selected = get('solicitud')
  const pages = Math.max(1, Math.ceil((query.data?.total ?? 0) / SIZE))
  return (
    <>
      <div className="filters border-b border-line px-4 py-2.5 md:[&_select]:w-auto">
        <form
          role="search"
          className="relative max-md:col-span-2"
          onSubmit={(event) => {
            event.preventDefault()
            filter({ q: text.trim() })
          }}
        >
          <Search size={15} aria-hidden className="absolute top-2 left-2 text-muted" />
          <input
            type="search"
            className="field w-60 pl-7! max-md:w-full"
            aria-label="Buscar solicitudes"
            placeholder="Código, asunto o dirección"
            value={text}
            onChange={(event) => {
              setText(event.target.value)
              if (!event.target.value) filter({ q: '' })
            }}
          />
        </form>
        <select
          className="field"
          aria-label="Estado"
          value={status}
          onChange={(event) => filter({ estado: event.target.value })}
        >
          <option value="">Todos los estados</option>
          <option value="abiertas">Abiertas</option>
          {Object.entries(requestStatusLabel).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select
          className="field"
          aria-label="Tipo"
          value={get('tipo')}
          onChange={(event) => filter({ tipo: event.target.value, tema: '' })}
        >
          <option value="">Todos los tipos</option>
          {Object.entries(requestKindLabel).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <SectorSelect
          archived
          aria-label="Sector"
          empty="Todos los sectores"
          value={get('sector')}
          onChange={(sector) => filter({ sector })}
        />
        <DepartmentSelect
          aria-label="Departamento"
          empty="Todos los departamentos"
          value={get('departamento')}
          onChange={(departamento) => filter({ departamento })}
        />
        {get('tema') && (
          <Button onClick={() => filter({ tema: '' })}>
            Tema: {topicLabel[get('tema') as InfrastructureTopic]}. Quitar
          </Button>
        )}
        {filtered && (
          <Button
            variant="quiet"
            onClick={() => {
              setText('')
              filter({ q: '', estado: '', tipo: '', tema: '', sector: '', departamento: '' })
            }}
          >
            Quitar filtros
          </Button>
        )}
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {query.isPending && <Skeletons rows={9} />}
        {query.isError && (
          <div className="p-4">
            <ErrorNote error={query.error} onRetry={() => void query.refetch()} />
          </div>
        )}
        {query.data?.total === 0 && (
          <Empty title={filtered ? 'Ninguna solicitud coincide' : 'Aún no hay solicitudes'}>
            {filtered && 'Cambia o quita los filtros para ver más.'}
          </Empty>
        )}
        {!!query.data?.items.length && (
          <table className="grid-table">
            <thead>
              <tr>
                <th>Solicitud</th>
                <th>Estado</th>
                <th className="@max-3xl:hidden">Sector</th>
                <th className="@max-4xl:hidden">Departamento</th>
                <th className="@max-md:hidden">Recibida</th>
              </tr>
            </thead>
            <tbody>
              {query.data.items.map((item) => (
                <tr
                  key={item.id}
                  aria-selected={item.id === selected}
                  className="cursor-pointer hover:bg-raised aria-selected:bg-accent-soft"
                  onClick={() => set({ solicitud: item.id })}
                >
                  <td>
                    <button type="button" className="text-left font-semibold hover:underline">
                      {item.subject}
                    </button>
                    <p className="text-[13px] text-muted">
                      {item.code}
                      {item.address && `, ${item.address}`}
                    </p>
                  </td>
                  <td>
                    <RequestStatusTag status={item.status} />
                  </td>
                  <td className="whitespace-nowrap @max-3xl:hidden">
                    {item.sector?.name ?? 'Sin sector'}
                  </td>
                  <td className="@max-4xl:hidden">{item.department?.name ?? 'Sin derivar'}</td>
                  <td className="whitespace-nowrap @max-md:hidden">
                    {formatDateTime(item.created_at, timeZone)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {query.data && (
        <footer className="flex items-center justify-between border-t border-line px-4 py-1.5">
          <p className="text-muted">
            {query.data.total} {query.data.total === 1 ? 'solicitud' : 'solicitudes'}
          </p>
          <div className="flex items-center gap-1">
            <IconButton
              label="Página anterior"
              disabled={page <= 1}
              onClick={() => set({ pagina: String(page - 1) })}
            >
              <ChevronLeft size={17} />
            </IconButton>
            {page} de {pages}
            <IconButton
              label="Página siguiente"
              disabled={page >= pages}
              onClick={() => set({ pagina: String(page + 1) })}
            >
              <ChevronRight size={17} />
            </IconButton>
          </div>
        </footer>
      )}
    </>
  )
}

function Recurring({ address }: { address: Address }) {
  const { timeZone } = useSession()
  const query = useCommunity<RecurringProblem[]>('recurring')
  return (
    <div className="min-h-0 flex-1 overflow-auto">
      <p className="px-4 py-3 text-muted">
        Problemas de infraestructura informados tres o más veces en un mismo sector durante los
        últimos 90 días. Las solicitudes rechazadas no cuentan.
      </p>
      {query.isPending && <Skeletons rows={5} />}
      <ErrorNote error={query.error} onRetry={() => void query.refetch()} />
      {query.data?.length === 0 && <Empty title="Ningún problema se ha repetido tanto" />}
      {!!query.data?.length && (
        <table className="grid-table">
          <thead>
            <tr>
              <th>Problema</th>
              <th>Sector</th>
              <th className="text-right!">Informes</th>
              <th className="text-right!">Sin resolver</th>
              <th>Último informe</th>
            </tr>
          </thead>
          <tbody>
            {query.data.map((item) => (
              <tr key={`${item.topic}${item.sector?.id}`}>
                <td>
                  <button
                    type="button"
                    className="font-semibold hover:underline"
                    onClick={() =>
                      address.set({
                        vista: null,
                        tipo: 'infrastructure',
                        tema: item.topic,
                        sector: item.sector?.id ?? null,
                        estado: null,
                        departamento: null,
                        q: null,
                        pagina: null,
                        solicitud: null,
                      })
                    }
                  >
                    {topicLabel[item.topic]}
                  </button>
                </td>
                <td>{item.sector?.name ?? 'Sin sector'}</td>
                <td className="text-right">{item.total}</td>
                <td className="text-right">{item.open}</td>
                <td>{formatDateTime(item.last_reported_at, timeZone)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function Figure({ value, label, alert }: { value: string; label: string; alert?: boolean }) {
  return (
    <p className={alert ? 'text-critical' : ''}>
      <strong className="text-lg font-semibold">{value}</strong>{' '}
      <span className={alert ? '' : 'text-muted'}>{label}</span>
    </p>
  )
}

export default function CommunityPage() {
  const { can } = useSession()
  const address = useAddress()
  const view = (address.get('vista') || 'solicitudes') as View
  const selected = view === 'solicitudes' ? address.get('solicitud') : ''
  const [creating, setCreating] = useState(false)
  const summary = useCommunity<CommunitySummary>('summary').data
  const panel = usePanelWidth('community', 430, 340, 640)
  const action = {
    solicitudes: 'Registrar solicitud',
    recurrentes: null,
    reuniones: 'Agendar reunión',
    compromisos: null,
    organizaciones: 'Agregar organización',
  }[view]
  return (
    <div className="flex h-full bg-panel">
      <section
        aria-label="Gestión comunitaria"
        className={`@container min-w-0 flex-1 flex-col ${selected ? 'hidden lg:flex' : 'flex'}`}
      >
        <div className="flex min-h-14 items-start justify-between gap-4 px-4 pt-3 pb-1">
          <div className="flex min-h-8 flex-wrap items-center gap-x-5 @max-2xl:[&>p]:hidden">
            <h1 className="text-lg font-semibold">Comunidad</h1>
            {summary && (
              <>
                <Figure value={String(summary.open_requests)} label="solicitudes abiertas" />
                <Figure value={String(summary.unreferred_requests)} label="sin derivar" />
                <Figure
                  value={String(summary.overdue_commitments)}
                  label={
                    summary.overdue_commitments === 1
                      ? 'compromiso vencido'
                      : 'compromisos vencidos'
                  }
                  alert={summary.overdue_commitments > 0}
                />
                {summary.satisfaction !== null && (
                  <Figure
                    value={`${summary.satisfaction.toLocaleString('es-CL')} de 5`}
                    label={`satisfacción, ${summary.satisfaction_answers} respuestas`}
                  />
                )}
              </>
            )}
          </div>
          {action && can('community.manage') && (
            <Button variant="primary" onClick={() => setCreating(true)}>
              <Plus size={16} aria-hidden /> {action}
            </Button>
          )}
        </div>
        <Tabs<View>
          label="Secciones de comunidad"
          value={view}
          onChange={(vista) => address.set({ vista: vista === 'solicitudes' ? null : vista })}
          items={[
            { id: 'solicitudes', label: 'Solicitudes' },
            { id: 'recurrentes', label: 'Problemas recurrentes' },
            { id: 'reuniones', label: 'Reuniones y actividades' },
            { id: 'compromisos', label: 'Compromisos', count: summary?.pending_commitments },
            { id: 'organizaciones', label: 'Organizaciones' },
          ]}
        />
        {view === 'solicitudes' && <Requests address={address} />}
        {view === 'recurrentes' && <Recurring address={address} />}
        {view === 'reuniones' && <Meetings />}
        {view === 'compromisos' && <Commitments />}
        {view === 'organizaciones' && <Directory />}
      </section>
      {selected && (
        <>
          <Splitter label="Ancho del panel de la solicitud" panel={panel} side="right" />
          <aside style={panel.style} className="shrink-0 max-lg:w-full!">
            <RequestPanel
              key={selected}
              id={selected}
              onClose={() => address.set({ solicitud: null })}
            />
          </aside>
        </>
      )}
      {creating && view === 'solicitudes' && (
        <RequestForm
          onClose={() => setCreating(false)}
          onSaved={(id) => {
            setCreating(false)
            address.set({ solicitud: id })
          }}
        />
      )}
      {creating && view === 'reuniones' && <MeetingDialog onClose={() => setCreating(false)} />}
      {creating && view === 'organizaciones' && (
        <OrganizationDialog onClose={() => setCreating(false)} />
      )}
    </div>
  )
}
