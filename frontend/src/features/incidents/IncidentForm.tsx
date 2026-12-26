import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, useState } from 'react'
import { api } from '../../api/client'
import { useSession } from '../../api/session'
import type { IncidentCreate, IncidentDetail, IncidentSource, Priority } from '../../api/types'
import { Button, Dialog, ErrorNote, Field, fieldErrors } from '../../components/ui'
import type { LngLat } from '../../lib/geo'
import { PRIORITIES, priorityLabel, sourceLabel } from '../../lib/labels'
import { useLive } from '../../stores'
import { useCategories, useMapIncidents, useSectors } from './queries'

const MapView = lazy(() => import('../../map/MapView').then((m) => ({ default: m.MapView })))

interface Assignee {
  id: string
  full_name: string
}

/** Registers an incident, or edits the given one. */
export function IncidentForm({
  incident,
  onClose,
  onSaved,
}: {
  incident?: IncidentDetail
  onClose: () => void
  onSaved: (incident: IncidentDetail) => void
}) {
  const { me, can } = useSession()
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  const categories = useCategories()
  const sectors = useSectors()
  const open = useMapIncidents({ open_only: true })
  const assignees = useQuery({
    queryKey: ['assignees'],
    queryFn: () => api<Assignee[]>('/assignees'),
    enabled: !!incident && can('incidents.update'),
  })
  const [category, setCategory] = useState(incident?.category.id ?? '')
  const [subcategory, setSubcategory] = useState(incident?.subcategory?.id ?? '')
  const [priority, setPriority] = useState<Priority | ''>(incident?.priority ?? '')
  const [source, setSource] = useState<IncidentSource>(incident?.source ?? 'phone')
  const [description, setDescription] = useState(incident?.description ?? '')
  const [address, setAddress] = useState(incident?.address ?? '')
  const [assignee, setAssignee] = useState(incident?.assignee?.id ?? '')
  const [position, setPosition] = useState<LngLat | null>(
    incident ? [incident.lng, incident.lat] : null,
  )
  const [moved, setMoved] = useState(false)
  const [missing, setMissing] = useState(false)

  const save = useMutation({
    mutationFn: () => {
      const location = position ? { lng: position[0], lat: position[1] } : undefined
      const shared = {
        category_id: category,
        subcategory_id: subcategory || null,
        description,
        address: address || null,
      }
      if (incident)
        return api<IncidentDetail>(`/incidents/${incident.id}`, {
          method: 'PATCH',
          body: {
            ...shared,
            version: incident.version,
            priority: priority || incident.priority,
            assignee_id: assignee || null,
            ...(moved ? { location } : {}),
          },
        })
      if (!location) throw new Error('Marca la ubicación en el mapa.')
      return api<IncidentDetail>('/incidents', {
        method: 'POST',
        body: { ...shared, location, source, priority: priority || null } satisfies IncidentCreate,
      })
    },
    onSuccess: (saved) => {
      client.setQueryData(['incident', saved.id], saved)
      for (const key of ['incidents', 'map-incidents', 'overview', 'activity'])
        void client.invalidateQueries({ queryKey: [key] })
      toast(incident ? `${saved.code} actualizado` : `${saved.code} registrado`)
      onSaved(saved)
    },
    onError: () => {
      if (incident) void client.invalidateQueries({ queryKey: ['incident', incident.id] })
    },
  })
  const errors = fieldErrors(save.error)
  const parents = categories.data?.filter(
    (item) => !item.parent_id && (item.is_active || item.id === category),
  )
  const children = categories.data?.filter((item) => item.parent_id === category && item.is_active)
  const suggested = categories.data?.find((item) => item.id === category)?.default_priority

  return (
    <Dialog
      wide
      title={incident ? `Editar ${incident.code}` : 'Registrar incidente'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="incident-form" variant="primary" busy={save.isPending}>
            {incident ? 'Guardar cambios' : 'Registrar incidente'}
          </Button>
        </>
      }
    >
      <form
        id="incident-form"
        className="grid gap-5 md:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault()
          if (!position) setMissing(true)
          else save.mutate()
        }}
      >
        <div className="space-y-3">
          <Field label="Categoría" error={errors.category_id}>
            <select
              className="field"
              required
              value={category}
              onChange={(event) => {
                setCategory(event.target.value)
                setSubcategory('')
              }}
            >
              <option value="">Selecciona una categoría</option>
              {parents?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Subcategoría">
            <select
              className="field"
              value={subcategory}
              disabled={!children?.length}
              onChange={(event) => setSubcategory(event.target.value)}
            >
              <option value="">Sin especificar</option>
              {children?.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Prioridad">
              <select
                className="field"
                value={priority}
                onChange={(event) => setPriority(event.target.value as Priority | '')}
              >
                {!incident && (
                  <option value="">
                    {suggested
                      ? `Según categoría (${priorityLabel[suggested]})`
                      : 'Según categoría'}
                  </option>
                )}
                {PRIORITIES.map((item) => (
                  <option key={item} value={item}>
                    {priorityLabel[item]}
                  </option>
                ))}
              </select>
            </Field>
            {incident ? (
              <Field label="Responsable">
                <select
                  className="field"
                  value={assignee}
                  onChange={(event) => setAssignee(event.target.value)}
                >
                  <option value="">Sin responsable</option>
                  {(assignees.data ?? (incident.assignee ? [incident.assignee] : [])).map(
                    (item) => (
                      <option key={item.id} value={item.id}>
                        {item.full_name}
                      </option>
                    ),
                  )}
                </select>
              </Field>
            ) : (
              <Field label="Origen">
                <select
                  className="field"
                  value={source}
                  onChange={(event) => setSource(event.target.value as IncidentSource)}
                >
                  {Object.entries(sourceLabel).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </Field>
            )}
          </div>
          <Field
            label="Descripción"
            hint="Describe el hecho. Evita nombres, RUT y teléfonos."
            error={errors.description}
          >
            <textarea
              className="field"
              rows={4}
              required
              maxLength={4000}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          <Field label="Dirección de referencia">
            <input
              className="field"
              maxLength={160}
              value={address}
              onChange={(event) => setAddress(event.target.value)}
            />
          </Field>
        </div>
        <div className="flex min-h-72 flex-col">
          <p className="mb-1 font-medium">Ubicación</p>
          <div className="min-h-0 flex-1 overflow-hidden rounded-md border border-line-strong">
            <Suspense fallback={<div className="skeleton size-full" />}>
              <MapView
                label="Mapa para marcar la ubicación"
                center={
                  position ?? [me.organization?.center_lng ?? 0, me.organization?.center_lat ?? 0]
                }
                zoom={incident ? 15 : (me.organization?.zoom ?? 13)}
                sectors={sectors.data}
                incidents={incident ? undefined : open.data}
                picked={position}
                onPick={(value) => {
                  setPosition(value)
                  setMoved(true)
                  setMissing(false)
                }}
              />
            </Suspense>
          </div>
          <p
            className={`mt-1 text-[13px] ${missing ? 'text-critical' : 'text-muted'}`}
            role="status"
          >
            {position
              ? `Marcada en ${position[1].toFixed(5)}, ${position[0].toFixed(5)}`
              : 'Haz clic en el mapa para marcar el lugar. Los incidentes abiertos ayudan a evitar duplicados.'}
          </p>
        </div>
        {save.isError && (
          <div className="md:col-span-2">
            <ErrorNote error={save.error} />
          </div>
        )}
      </form>
    </Dialog>
  )
}
