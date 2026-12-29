import { useState } from 'react'
import { useSession } from '../../api/session'
import type { CommunityOrganization, CommunityOrganizationInput, Department } from '../../api/types'
import {
  Button,
  Dialog,
  Empty,
  ErrorNote,
  Field,
  fieldErrors,
  Skeletons,
} from '../../components/ui'
import { organizationKindLabel } from '../../lib/labels'
import { SectorSelect } from '../SectorSelect'
import { useCommunityAction, useDepartments, useOrganizations } from './shared'

export function OrganizationDialog({
  item,
  onClose,
}: {
  item?: CommunityOrganization
  onClose: () => void
}) {
  const [form, setForm] = useState({
    name: item?.name ?? '',
    kind: item?.kind ?? ('neighborhood_council' as CommunityOrganization['kind']),
    sector: item?.sector?.id ?? '',
    contact: item?.contact ?? '',
    active: item?.is_active ?? true,
  })
  const set = (changes: Partial<typeof form>) => setForm({ ...form, ...changes })
  const save = useCommunityAction<undefined>(
    () => {
      const body: CommunityOrganizationInput = {
        name: form.name,
        kind: form.kind,
        sector_id: form.sector || null,
        contact: form.contact || null,
        is_active: form.active,
      }
      return item
        ? { path: `organizations/${item.id}`, method: 'PUT', body }
        : { path: 'organizations', body }
    },
    item ? 'Organización actualizada' : 'Organización agregada',
  )
  const errors = fieldErrors(save.error)
  return (
    <Dialog
      title={item ? 'Editar organización' : 'Agregar organización'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="organization-form" variant="primary" busy={save.isPending}>
            {item ? 'Guardar cambios' : 'Agregar organización'}
          </Button>
        </>
      }
    >
      <form
        id="organization-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(undefined, { onSuccess: onClose })
        }}
      >
        <Field label="Nombre" error={errors.name}>
          <input
            className="field"
            required
            maxLength={160}
            value={form.name}
            onChange={(event) => set({ name: event.target.value })}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Tipo">
            <select
              className="field"
              value={form.kind}
              onChange={(event) =>
                set({ kind: event.target.value as CommunityOrganization['kind'] })
              }
            >
              {Object.entries(organizationKindLabel).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Sector">
            <SectorSelect value={form.sector} onChange={(sector) => set({ sector })} />
          </Field>
        </div>
        <Field label="Contacto" hint="Teléfono o correo de la organización">
          <input
            className="field"
            maxLength={160}
            value={form.contact}
            onChange={(event) => set({ contact: event.target.value })}
          />
        </Field>
        {item && (
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="accent-accent"
              checked={form.active}
              onChange={(event) => set({ active: event.target.checked })}
            />
            Organización activa
          </label>
        )}
        {!errors.name && <ErrorNote error={save.error} />}
      </form>
    </Dialog>
  )
}

function Departments() {
  const { can } = useSession()
  const departments = useDepartments()
  const [name, setName] = useState('')
  const create = useCommunityAction<undefined>(
    () => ({ path: 'departments', body: { name } }),
    'Departamento agregado',
  )
  const toggle = useCommunityAction<Department>(
    (item) => ({
      path: `departments/${item.id}`,
      method: 'PATCH',
      body: { is_active: !item.is_active },
    }),
    'Departamento actualizado',
  )
  const manages = can('community.manage')
  return (
    <section
      aria-label="Departamentos municipales"
      className="w-80 shrink-0 overflow-y-auto border-l border-line px-4 py-3 max-lg:w-full max-lg:border-t max-lg:border-l-0"
    >
      <h2 className="font-semibold">Departamentos municipales</h2>
      <p className="text-muted">Reciben derivaciones y responden por los compromisos.</p>
      <ul className="my-2 divide-y divide-line">
        {departments.data?.map((item) => (
          <li key={item.id} className="flex min-h-10 items-center justify-between gap-2 py-1">
            <span className={item.is_active ? '' : 'text-muted'}>
              {item.name}
              {!item.is_active && ' (inactivo)'}
            </span>
            {manages && (
              <Button
                variant="quiet"
                aria-label={`${item.is_active ? 'Desactivar' : 'Activar'} ${item.name}`}
                busy={toggle.isPending && toggle.variables.id === item.id}
                onClick={() => toggle.mutate(item)}
              >
                {item.is_active ? 'Desactivar' : 'Activar'}
              </Button>
            )}
          </li>
        ))}
      </ul>
      <ErrorNote error={departments.error ?? toggle.error} />
      {manages && (
        <form
          className="space-y-2"
          onSubmit={(event) => {
            event.preventDefault()
            create.mutate(undefined, { onSuccess: () => setName('') })
          }}
        >
          <Field label="Nuevo departamento" error={fieldErrors(create.error).name}>
            <input
              className="field"
              required
              maxLength={160}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </Field>
          <Button type="submit" busy={create.isPending} disabled={!name.trim()}>
            Agregar departamento
          </Button>
        </form>
      )}
    </section>
  )
}

export function Directory() {
  const { can } = useSession()
  const organizations = useOrganizations()
  const [editing, setEditing] = useState<CommunityOrganization | null>(null)
  const manages = can('community.manage')
  return (
    <div className="flex min-h-0 flex-1 max-lg:flex-col max-lg:overflow-auto">
      <div className="min-w-0 flex-1 overflow-auto max-lg:flex-none">
        {organizations.isPending && <Skeletons rows={7} />}
        <ErrorNote error={organizations.error} onRetry={() => void organizations.refetch()} />
        {organizations.data?.length === 0 && (
          <Empty title="Aún no hay organizaciones registradas" />
        )}
        {!!organizations.data?.length && (
          <table className="grid-table">
            <thead>
              <tr>
                <th>Nombre</th>
                <th>Tipo</th>
                <th>Sector</th>
                <th>Contacto</th>
              </tr>
            </thead>
            <tbody>
              {organizations.data.map((item) => (
                <tr key={item.id} className={item.is_active ? '' : 'text-muted'}>
                  <td>
                    {manages ? (
                      <button
                        type="button"
                        className="text-left font-semibold hover:underline"
                        onClick={() => setEditing(item)}
                      >
                        {item.name}
                      </button>
                    ) : (
                      <span className="font-semibold">{item.name}</span>
                    )}
                    {!item.is_active && ' (inactiva)'}
                  </td>
                  <td>{organizationKindLabel[item.kind]}</td>
                  <td>{item.sector?.name ?? 'Sin sector'}</td>
                  <td>{item.contact ?? 'Sin registrar'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <Departments />
      {editing && <OrganizationDialog item={editing} onClose={() => setEditing(null)} />}
    </div>
  )
}
