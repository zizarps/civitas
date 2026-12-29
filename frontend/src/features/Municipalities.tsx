import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import { useSession } from '../api/session'
import type { Organization, OrganizationSummary } from '../api/types'
import {
  Button,
  Empty,
  ErrorNote,
  Field,
  fieldErrors,
  PanelForm,
  Skeletons,
} from '../components/ui'
import type { LngLat } from '../lib/geo'
import { timezoneLabel } from '../lib/labels'
import { formatDateTime } from '../lib/time'
import { MapView, type MapFrame } from '../map/MapView'
import { useLive } from '../stores'
import { useAllOrganizations, useEnterOrganization } from './organizations'

const CHILE: MapFrame = { center: [-71.2, -35.5], zoom: 4.2 }
/** Further out, a municipality would open on half the country. The server asks for the same. */
const MIN_ZOOM = 8

const frameOf = (item: Organization): MapFrame => ({
  center: [item.center_lng, item.center_lat],
  zoom: item.zoom,
})
const asPoint = ([lng, lat]: LngLat) => ({ lng, lat })
const accounts = (count: number) => (count === 1 ? '1 cuenta' : `${count} cuentas`)

function useSaveOrganization() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: object }) =>
      api<Organization>(id ? `/organizations/${id}` : '/organizations', {
        method: id ? 'PATCH' : 'POST',
        body,
      }),
    onSuccess: () =>
      Promise.all(
        [['me'], ['organizations']].map((queryKey) => client.invalidateQueries({ queryKey })),
      ),
  })
}

function MunicipalityForm({
  item,
  frame,
  editable,
  onClose,
}: {
  item?: Organization | OrganizationSummary
  /** What the map shows, or null while it has not been moved. */
  frame: MapFrame | null
  editable: boolean
  onClose?: () => void
}) {
  const toast = useLive((state) => state.toast)
  const save = useSaveOrganization()
  const [name, setName] = useState(item?.name ?? '')
  const [timezone, setTimezone] = useState(item?.timezone ?? 'America/Santiago')
  const wasActive = item && 'is_active' in item ? item.is_active : undefined
  const [active, setActive] = useState(wasActive ?? true)
  const [categories, setCategories] = useState(true)
  const [admin, setAdmin] = useState({ full_name: '', email: '', password: '' })
  const [unframed, setUnframed] = useState(false)
  const errors = fieldErrors(save.error)
  const tooFar = item ? !!frame && frame.zoom < MIN_ZOOM : !frame || frame.zoom < MIN_ZOOM

  const submit = () => {
    setUnframed(tooFar)
    if (tooFar) return
    const body = {
      name,
      timezone,
      ...(frame && { center: asPoint(frame.center), zoom: frame.zoom }),
      ...(item
        ? wasActive !== undefined && active !== wasActive && { is_active: active }
        : { standard_categories: categories, administrator: admin }),
    }
    save.mutate(
      { id: item?.id, body },
      {
        onSuccess: () => {
          toast(item ? 'Cambios guardados' : `${name} ya puede empezar a trabajar`)
          onClose?.()
        },
      },
    )
  }

  return (
    <PanelForm
      title={item ? 'Datos del municipio' : 'Nuevo municipio'}
      submitLabel={item ? 'Guardar cambios' : 'Crear municipio'}
      busy={save.isPending}
      error={Object.keys(errors).length ? null : save.error}
      onSubmit={submit}
      onClose={onClose}
      readOnly={!editable}
    >
      <Field label="Nombre" error={errors.name}>
        <input
          className="field"
          required
          maxLength={160}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <Field
        label="Zona horaria"
        hint="Fechas, turnos e informes usan esta hora."
        error={errors.timezone}
      >
        <select
          className="field"
          value={timezone}
          onChange={(event) => setTimezone(event.target.value)}
        >
          {Object.entries(timezoneLabel).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      {editable && (
        <div>
          <p className="font-medium">Vista del mapa</p>
          <p
            role={unframed && tooFar ? 'alert' : undefined}
            className={`mt-1 text-[13px] ${unframed && tooFar ? 'text-critical' : 'text-muted'}`}
          >
            {unframed && tooFar
              ? 'Acerca el mapa hasta que se vea solo la comuna.'
              : 'Mueve y acerca el mapa hasta encuadrar la comuna. Así lo verá el equipo al abrirlo.'}
          </p>
        </div>
      )}
      {!item && (
        <>
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              className="mt-1 accent-accent"
              checked={categories}
              onChange={(event) => setCategories(event.target.checked)}
            />
            <span>
              Agregar las categorías habituales
              <span className="block text-[13px] text-muted">
                Ruidos molestos, tránsito, emergencias y otras tres. Se pueden cambiar después.
              </span>
            </span>
          </label>
          <fieldset className="space-y-3 border-t border-line pt-4">
            <legend className="sr-only">Primera cuenta</legend>
            <div aria-hidden>
              <p className="font-semibold">Primera cuenta</p>
              <p className="text-[13px] text-muted">
                Será de quien administre el municipio y podrá crear las demás.
              </p>
            </div>
            <Field label="Nombre completo" error={errors['administrator.full_name']}>
              <input
                className="field"
                required
                maxLength={160}
                autoComplete="off"
                value={admin.full_name}
                onChange={(event) => setAdmin({ ...admin, full_name: event.target.value })}
              />
            </Field>
            <Field label="Correo" error={errors['administrator.email']}>
              <input
                className="field"
                type="email"
                required
                autoComplete="off"
                value={admin.email}
                onChange={(event) => setAdmin({ ...admin, email: event.target.value })}
              />
            </Field>
            <Field
              label="Contraseña"
              hint="12 caracteres o más."
              error={errors['administrator.password']}
            >
              <input
                className="field"
                type="password"
                autoComplete="new-password"
                required
                minLength={12}
                value={admin.password}
                onChange={(event) => setAdmin({ ...admin, password: event.target.value })}
              />
            </Field>
          </fieldset>
        </>
      )}
      {wasActive !== undefined && (
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1 accent-accent"
            checked={active}
            onChange={(event) => setActive(event.target.checked)}
          />
          <span>
            Municipio activo
            <span className="block text-[13px] text-muted">
              Al desactivarlo se cierran las sesiones de sus cuentas y no pueden volver a ingresar.
              Sus datos se conservan.
            </span>
          </span>
        </label>
      )}
    </PanelForm>
  )
}

function MunicipalityList({
  items,
  editable,
  onOpen,
  onCreate,
}: {
  items: OrganizationSummary[]
  editable: boolean
  onOpen: (item: OrganizationSummary) => void
  onCreate: () => void
}) {
  const { me, timeZone } = useSession()
  const enter = useEnterOrganization()
  return (
    <section aria-label="Municipios">
      <div className="flex items-center justify-between gap-2 px-4 py-3">
        <h2 className="font-semibold">Municipios</h2>
        {editable && (
          <Button onClick={onCreate}>
            <Plus size={15} aria-hidden /> Crear municipio
          </Button>
        )}
      </div>
      {items.length === 0 && (
        <Empty title="Todavía no hay municipios">
          Crea el primero para empezar a registrar incidentes.
        </Empty>
      )}
      <ul>
        {items.map((item) => (
          <li
            key={item.id}
            className="flex items-center gap-2 border-t border-line pr-4 hover:bg-raised"
          >
            <button
              type="button"
              className="min-w-0 flex-1 py-2 pl-4 text-left"
              onClick={() => onOpen(item)}
            >
              <span className={`block truncate ${item.is_active ? 'font-medium' : 'text-muted'}`}>
                {item.name}
              </span>
              <span className="block text-[13px] text-muted">
                {item.is_active ? accounts(item.active_accounts) : 'Desactivado'}
                {item.last_login_at &&
                  `, último ingreso ${formatDateTime(item.last_login_at, timeZone)}`}
              </span>
            </button>
            {item.id === me.organization?.id ? (
              <span className="text-[13px] text-muted">Estás aquí</span>
            ) : (
              <Button
                aria-label={`Entrar a ${item.name}`}
                busy={enter.isPending && enter.variables === item.id}
                disabled={!editable}
                onClick={() => enter.mutate(item.id)}
              >
                Entrar
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Municipalities({ editable }: { editable: boolean }) {
  const { me, can } = useSession()
  const platform = can('platform.manage')
  const all = useAllOrganizations(platform)
  const [opened, setOpened] = useState<OrganizationSummary | 'new' | null>(null)
  const [frame, setFrame] = useState<MapFrame | null>(null)
  if (platform && all.isPending) return <Skeletons />
  if (all.isError) return <ErrorNote error={all.error} onRetry={() => void all.refetch()} />

  const open = (item: OrganizationSummary | 'new' | null) => {
    setOpened(item)
    setFrame(null)
  }
  const own = me.organization
  const item = opened === 'new' ? null : (opened ?? own)
  const shown = item ? frameOf(item) : CHILE
  const inForm = !platform || opened !== null
  return (
    <div className="flex h-full max-md:flex-col-reverse">
      <div className="w-80 shrink-0 overflow-y-auto border-line max-md:h-3/5 max-md:w-full max-md:border-t md:border-r">
        {inForm ? (
          <MunicipalityForm
            key={item?.id ?? 'new'}
            item={item ?? undefined}
            frame={frame}
            editable={editable}
            onClose={platform ? () => open(null) : undefined}
          />
        ) : (
          <MunicipalityList
            items={all.data ?? []}
            editable={editable}
            onOpen={open}
            onCreate={() => open('new')}
          />
        )}
      </div>
      <div className="min-h-0 min-w-0 flex-1">
        <MapView
          key={item?.id ?? 'new'}
          label="Vista del municipio en el mapa"
          center={shown.center}
          zoom={shown.zoom}
          onFrame={inForm ? setFrame : undefined}
        />
      </div>
    </div>
  )
}
