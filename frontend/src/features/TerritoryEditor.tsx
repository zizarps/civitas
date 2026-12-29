import { useMutation, useQueryClient } from '@tanstack/react-query'
import { MapPinPlus, PencilLine, Undo2 } from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import { useSession } from '../api/session'
import type { Feature, PlaceKind, SectorSaved } from '../api/types'
import { Button, Empty, ErrorNote, Field, fieldErrors, Skeletons } from '../components/ui'
import { boundsOf, ringOf, type Draft, type LngLat } from '../lib/geo'
import { placeKindLabel } from '../lib/labels'
import { MapView } from '../map/MapView'
import { useLive } from '../stores'
import { useAllSectors, usePlaces } from './incidents/queries'

const NEW: Draft = { ring: [], closed: false }
const asPoint = ([lng, lat]: LngLat) => ({ lng, lat })

function useTerritoryChange<T, R>(request: (input: T) => Promise<R>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: request,
    onSettled: () =>
      Promise.all(
        [['sectors'], ['places']].map((queryKey) => client.invalidateQueries({ queryKey })),
      ),
  })
}

function FormShell({
  title,
  busy,
  error,
  onSubmit,
  onClose,
  children,
  extra,
}: {
  title: string
  busy: boolean
  error: unknown
  onSubmit: () => void
  onClose: () => void
  children: ReactNode
  extra?: ReactNode
}) {
  return (
    <form
      aria-label={title}
      className="space-y-4 p-4"
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit()
      }}
    >
      <h2 className="text-base font-semibold">{title}</h2>
      {children}
      <ErrorNote error={error} />
      <div className="flex gap-2">
        <Button type="submit" variant="primary" busy={busy}>
          Guardar
        </Button>
        <Button onClick={onClose}>Descartar</Button>
      </div>
      {extra}
    </form>
  )
}

function SectorForm({
  sector,
  draft,
  onDraft,
  onClose,
}: {
  sector?: Feature
  draft: Draft | null
  onDraft: (draft: Draft) => void
  onClose: () => void
}) {
  const toast = useLive((state) => state.toast)
  const [name, setName] = useState(String(sector?.properties.name ?? ''))
  const [code, setCode] = useState(String(sector?.properties.code ?? ''))
  const [initial] = useState(draft)
  const [unfinished, setUnfinished] = useState(false)
  const active = sector?.properties.is_active !== false
  const save = useTerritoryChange((body: object) =>
    api<SectorSaved>(sector ? `/geo/sectors/${sector.id}` : '/geo/sectors', {
      method: sector ? 'PATCH' : 'POST',
      body,
    }),
  )
  const errors = fieldErrors(save.error)
  const finish = (saved: SectorSaved, message: string) => {
    const neighbours = saved.trimmed_by.join(', ')
    toast(neighbours ? `${message}. Se recortó lo que ya pertenece a ${neighbours}.` : message)
    onClose()
  }
  const submit = () => {
    const redrawn = draft !== initial
    if (draft && !draft.closed) return setUnfinished(true)
    save.mutate(
      { name, code, ...(redrawn && draft ? { boundary: draft.ring.map(asPoint) } : {}) },
      { onSuccess: (saved) => finish(saved, 'Sector guardado') },
    )
  }
  return (
    <FormShell
      title={sector ? 'Editar sector' : 'Nuevo sector'}
      busy={save.isPending}
      error={errors.code ? null : save.error}
      onSubmit={submit}
      onClose={onClose}
      extra={
        sector && (
          <div className="border-t border-line pt-4">
            <p className="mb-2 text-muted">
              {active
                ? 'Un sector archivado deja de aparecer en el mapa y en los formularios. Los registros anteriores lo conservan.'
                : 'Este sector está archivado. Al recuperarlo vuelve a recibir incidentes.'}
            </p>
            <Button
              disabled={save.isPending}
              onClick={() =>
                save.mutate(
                  { is_active: !active },
                  {
                    onSuccess: (saved) =>
                      finish(saved, active ? 'Sector archivado' : 'Sector recuperado'),
                  },
                )
              }
            >
              {active ? 'Archivar sector' : 'Recuperar sector'}
            </Button>
          </div>
        )
      }
    >
      <Field label="Nombre">
        <input
          className="field"
          required
          maxLength={160}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <Field label="Código" error={errors.code}>
        <input
          className="field"
          required
          maxLength={12}
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
      </Field>
      <div>
        <h3 className="font-medium">Borde</h3>
        <p className="mt-1 text-muted">
          {!draft
            ? 'Este sector tiene varias partes o huecos. Para cambiar su borde hay que dibujarlo de nuevo.'
            : draft.closed
              ? 'Arrastra los puntos para ajustarlo. Los puntos pequeños agregan una esquina y el doble clic quita una.'
              : 'Haz clic en el mapa para marcar cada esquina, en orden. Termina en el primer punto o con doble clic.'}
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          {draft && !draft.closed && (
            <>
              <Button
                disabled={draft.ring.length < 3}
                onClick={() => onDraft({ ...draft, closed: true })}
              >
                Cerrar borde
              </Button>
              <Button
                disabled={draft.ring.length === 0}
                onClick={() => onDraft({ ...draft, ring: draft.ring.slice(0, -1) })}
              >
                <Undo2 size={15} aria-hidden /> Quitar último punto
              </Button>
            </>
          )}
          {(!draft || draft.closed) && (
            <Button onClick={() => onDraft(NEW)}>
              <PencilLine size={15} aria-hidden /> Dibujar de nuevo
            </Button>
          )}
        </div>
        {unfinished && draft && !draft.closed && (
          <p role="alert" className="mt-2 text-critical">
            Falta cerrar el borde del sector.
          </p>
        )}
      </div>
    </FormShell>
  )
}

function PlaceForm({
  place,
  position,
  onClose,
}: {
  place?: Feature
  position: LngLat | null
  onClose: () => void
}) {
  const toast = useLive((state) => state.toast)
  const [name, setName] = useState(String(place?.properties.name ?? ''))
  const [kind, setKind] = useState((place?.properties.kind ?? 'municipal') as PlaceKind)
  const [address, setAddress] = useState(String(place?.properties.address ?? ''))
  const [missing, setMissing] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const path = place ? `/geo/points-of-interest/${place.id}` : '/geo/points-of-interest'
  const save = useTerritoryChange((location: LngLat) =>
    api(path, {
      method: place ? 'PATCH' : 'POST',
      body: { name, kind, address: address || null, location: asPoint(location) },
    }),
  )
  const remove = useTerritoryChange(() => api(path, { method: 'DELETE' }))
  const finish = (message: string) => () => {
    toast(message)
    onClose()
  }
  return (
    <FormShell
      title={place ? 'Editar lugar' : 'Nuevo lugar'}
      busy={save.isPending}
      error={save.error ?? remove.error}
      onSubmit={() => {
        if (position) save.mutate(position, { onSuccess: finish('Lugar guardado') })
        else setMissing(true)
      }}
      onClose={onClose}
      extra={
        place && (
          <div className="border-t border-line pt-4">
            <Button
              variant="danger"
              busy={remove.isPending}
              onClick={() =>
                confirming
                  ? remove.mutate(undefined, { onSuccess: finish('Lugar eliminado') })
                  : setConfirming(true)
              }
            >
              {confirming ? 'Confirmar eliminación' : 'Eliminar lugar'}
            </Button>
          </div>
        )
      }
    >
      <Field label="Nombre">
        <input
          className="field"
          required
          maxLength={160}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <Field label="Tipo">
        <select
          className="field"
          value={kind}
          onChange={(event) => setKind(event.target.value as PlaceKind)}
        >
          {Object.entries(placeKindLabel).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Dirección">
        <input
          className="field"
          maxLength={160}
          value={address}
          onChange={(event) => setAddress(event.target.value)}
        />
      </Field>
      <p className={missing && !position ? 'text-critical' : 'text-muted'}>
        {position
          ? 'Haz clic en el mapa para moverlo.'
          : 'Haz clic en el mapa para marcar dónde está.'}
      </p>
    </FormShell>
  )
}

function Group({
  title,
  action,
  items,
  detail,
  onOpen,
}: {
  title: string
  action: ReactNode
  items: Feature[]
  detail: (item: Feature) => string
  onOpen: (item: Feature) => void
}) {
  return (
    <section aria-label={title} className="border-b border-line pb-2">
      <div className="flex items-center justify-between gap-2 px-4 py-3">
        <h2 className="font-semibold">{title}</h2>
        {action}
      </div>
      {items.length === 0 && <Empty title="Todavía no hay ninguno" />}
      <ul>
        {items.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className="flex w-full items-baseline justify-between gap-3 px-4 py-1.5 text-left hover:bg-raised"
              onClick={() => onOpen(item)}
            >
              <span
                className={`truncate ${item.properties.is_active === false ? 'text-muted' : 'font-medium'}`}
              >
                {String(item.properties.name)}
              </span>
              <span className="shrink-0 text-[13px] text-muted">{detail(item)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

type Editing = { type: 'sector' | 'place'; item?: Feature }

export default function TerritoryEditor() {
  const { me } = useSession()
  const sectors = useAllSectors()
  const places = usePlaces()
  const [editing, setEditing] = useState<Editing | null>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [position, setPosition] = useState<LngLat | null>(null)
  const { item } = editing ?? {}
  const shown = useMemo(() => {
    const features = (sectors.data?.features ?? []).filter(
      (sector) => sector.properties.is_active && !(draft && sector.id === item?.id),
    )
    return { type: 'FeatureCollection' as const, features, truncated: false }
  }, [sectors.data, draft, item])
  const otherPlaces = useMemo(
    () =>
      places.data && {
        ...places.data,
        features: places.data.features.filter((p) => p.id !== item?.id),
      },
    [places.data, item],
  )
  const bounds = useMemo(
    () =>
      item && editing?.type === 'sector'
        ? boundsOf([item])
        : boundsOf((sectors.data?.features ?? []).filter((sector) => sector.properties.is_active)),
    [item, editing?.type, sectors.data],
  )
  if (sectors.isPending || places.isPending) return <Skeletons />
  if (sectors.isError) return <ErrorNote error={sectors.error} />
  if (places.isError) return <ErrorNote error={places.error} />

  const editSector = (sector?: Feature) => {
    setEditing({ type: 'sector', item: sector })
    const ring = sector && ringOf(sector)
    setDraft(sector ? (ring ? { ring, closed: true } : null) : NEW)
  }
  const editPlace = (place?: Feature) => {
    setEditing({ type: 'place', item: place })
    setPosition(place ? (place.geometry.coordinates as LngLat) : null)
  }
  const close = () => {
    setEditing(null)
    setDraft(null)
    setPosition(null)
  }
  const inUse = (sector: Feature) => Number(Boolean(sector.properties.is_active))
  return (
    <div className="flex h-full max-md:flex-col-reverse">
      <div className="w-80 shrink-0 overflow-y-auto border-line max-md:h-1/2 max-md:w-full max-md:border-t md:border-r">
        {editing?.type === 'sector' && (
          <SectorForm sector={item} draft={draft} onDraft={setDraft} onClose={close} />
        )}
        {editing?.type === 'place' && (
          <PlaceForm place={item} position={position} onClose={close} />
        )}
        {!editing && (
          <>
            <Group
              title="Sectores"
              action={
                <Button onClick={() => editSector()}>
                  <PencilLine size={15} aria-hidden /> Dibujar sector
                </Button>
              }
              items={sectors.data.features.toSorted((a, b) => inUse(b) - inUse(a))}
              detail={(sector) =>
                sector.properties.is_active ? String(sector.properties.code) : 'Archivado'
              }
              onOpen={editSector}
            />
            <Group
              title="Lugares"
              action={
                <Button onClick={() => editPlace()}>
                  <MapPinPlus size={15} aria-hidden /> Agregar lugar
                </Button>
              }
              items={places.data.features}
              detail={(place) => placeKindLabel[place.properties.kind as PlaceKind]}
              onOpen={editPlace}
            />
          </>
        )}
      </div>
      <div className="min-h-0 min-w-0 flex-1">
        <MapView
          label="Mapa del territorio"
          center={[me.organization?.center_lng ?? 0, me.organization?.center_lat ?? 0]}
          zoom={me.organization?.zoom ?? 13}
          bounds={bounds}
          sectors={shown}
          places={otherPlaces}
          draft={draft}
          onDraft={setDraft}
          picked={position}
          onPick={editing?.type === 'place' ? setPosition : undefined}
        />
      </div>
    </div>
  )
}
