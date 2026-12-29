import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Plus } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { api } from '../api/client'
import { useMeta, useSession } from '../api/session'
import type { Audit, Category, Page, Permission, Priority, Role, Session, User } from '../api/types'
import { PriorityTag } from '../components/marks'
import { Button, Dialog, ErrorNote, Field, fieldErrors, Skeletons, Tabs } from '../components/ui'
import { auditActionLabel, PRIORITIES, priorityLabel } from '../lib/labels'
import { formatDateTime } from '../lib/time'
import { useLive } from '../stores'
import { useCategories } from './incidents/queries'

const TerritoryEditor = lazy(() => import('./TerritoryEditor'))
const Municipalities = lazy(() => import('./Municipalities'))

function useSave<T>(key: string, request: (input: T) => Promise<unknown>, message: string) {
  const client = useQueryClient()
  const toast = useLive((state) => state.toast)
  return useMutation({
    mutationFn: request,
    onSuccess: () => {
      toast(message)
      void client.invalidateQueries({ queryKey: [key] })
    },
  })
}

function UserDialog({ user, roles, onClose }: { user?: User; roles: Role[]; onClose: () => void }) {
  const { me } = useSession()
  const [name, setName] = useState(user?.full_name ?? '')
  const [email, setEmail] = useState(user?.email ?? '')
  const [role, setRole] = useState(user?.role.id ?? '')
  const [active, setActive] = useState(user?.is_active ?? true)
  const [password, setPassword] = useState('')
  const own = user?.id === me.id
  const save = useSave<undefined>(
    'users',
    () =>
      user
        ? api(`/users/${user.id}`, {
            method: 'PATCH',
            body: {
              full_name: name,
              ...(own ? {} : { role_id: role, is_active: active }),
              ...(password ? { password } : {}),
            },
          })
        : api('/users', {
            method: 'POST',
            body: { full_name: name, email, role_id: role, password },
          }),
    user ? 'Cuenta actualizada' : 'Cuenta creada',
  )
  const errors = fieldErrors(save.error)
  return (
    <Dialog
      title={user ? 'Editar cuenta' : 'Crear cuenta'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="user-form" variant="primary" busy={save.isPending}>
            {user ? 'Guardar cambios' : 'Crear cuenta'}
          </Button>
        </>
      }
    >
      <form
        id="user-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(undefined, { onSuccess: onClose })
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
        <Field label="Correo" error={errors.email}>
          <input
            className="field"
            type="email"
            required
            disabled={!!user}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </Field>
        <Field label="Rol" hint={own ? 'No puedes cambiar tu propio rol.' : undefined}>
          <select
            className="field"
            required
            disabled={own}
            value={role}
            onChange={(event) => setRole(event.target.value)}
          >
            <option value="">Selecciona un rol</option>
            {roles.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label={user ? 'Nueva contraseña' : 'Contraseña'}
          hint={
            user
              ? 'Déjala vacía para mantenerla. Al cambiarla se cierran sus sesiones.'
              : '12 caracteres o más.'
          }
          error={errors.password}
        >
          <input
            className="field"
            type="password"
            autoComplete="new-password"
            minLength={12}
            required={!user}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </Field>
        {user && !own && (
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="accent-accent"
              checked={active}
              onChange={(event) => setActive(event.target.checked)}
            />
            Cuenta activa
          </label>
        )}
        <ErrorNote error={save.error} />
      </form>
    </Dialog>
  )
}

function Users({ editable }: { editable: boolean }) {
  const { timeZone } = useSession()
  const users = useQuery({ queryKey: ['users'], queryFn: () => api<User[]>('/users') })
  const roles = useQuery({ queryKey: ['roles'], queryFn: () => api<Role[]>('/roles') })
  const [dialog, setDialog] = useState<{ user?: User } | null>(null)
  if (users.isPending) return <Skeletons />
  if (users.isError) return <ErrorNote error={users.error} />
  return (
    <>
      {editable && (
        <div className="flex justify-end p-3">
          <Button variant="primary" onClick={() => setDialog({})}>
            <Plus size={16} aria-hidden /> Crear cuenta
          </Button>
        </div>
      )}
      <table className="grid-table">
        <thead>
          <tr>
            <th>Nombre</th>
            <th>Correo</th>
            <th>Rol</th>
            <th>Estado</th>
            <th>Último ingreso</th>
            {editable && (
              <th>
                <span className="sr-only">Acciones</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {users.data.map((user) => (
            <tr key={user.id}>
              <td className="font-medium">{user.full_name}</td>
              <td>{user.email}</td>
              <td>{user.role.name}</td>
              <td>{user.is_active ? 'Activa' : 'Desactivada'}</td>
              <td>{user.last_login_at ? formatDateTime(user.last_login_at, timeZone) : 'Nunca'}</td>
              {editable && (
                <td className="text-right">
                  <Button onClick={() => setDialog({ user })}>Editar</Button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {dialog && (
        <UserDialog user={dialog.user} roles={roles.data ?? []} onClose={() => setDialog(null)} />
      )}
    </>
  )
}

/** Typed by permission, so that a new one cannot be left out of the table. */
const PERMISSION_LABELS: Record<Permission, string> = {
  'operations.read': 'Ver el centro de operaciones',
  'incidents.read': 'Ver todos los incidentes',
  'incidents.read_assigned': 'Ver incidentes de su unidad',
  'incidents.create': 'Registrar incidentes',
  'incidents.update': 'Editar incidentes',
  'incidents.close': 'Cerrar y reabrir incidentes',
  'incidents.export': 'Exportar incidentes',
  'dispatch.manage': 'Asignar unidades',
  'dispatch.respond': 'Informar avance de su unidad',
  'resources.read': 'Ver recursos',
  'resources.log': 'Escribir en la bitácora',
  'resources.manage': 'Administrar recursos',
  'shifts.read': 'Ver turnos',
  'shifts.manage': 'Administrar turnos',
  'community.read': 'Ver la gestión comunitaria',
  'community.manage': 'Gestionar solicitudes y reuniones',
  'analytics.read': 'Ver estadísticas',
  'users.read': 'Ver cuentas',
  'users.manage': 'Administrar cuentas',
  'territory.manage': 'Dibujar sectores y lugares',
  'settings.manage': 'Configurar el municipio y sus categorías',
  'audit.read': 'Ver auditoría',
  'platform.manage': 'Crear y administrar municipios',
}

function Roles() {
  const roles = useQuery({ queryKey: ['roles'], queryFn: () => api<Role[]>('/roles') })
  if (roles.isPending) return <Skeletons />
  if (roles.isError) return <ErrorNote error={roles.error} />
  return (
    <>
      <p className="p-3 text-muted">
        Se muestran los roles que puedes otorgar. Los permisos se definen en el código y se aplican
        en el servidor.
      </p>
      <table className="grid-table">
        <thead>
          <tr>
            <th>Permiso</th>
            {roles.data.map((role) => (
              <th key={role.id} className="text-center! whitespace-normal!">
                {role.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries(PERMISSION_LABELS).map(([permission, label]) => (
            <tr key={permission}>
              <td>{label}</td>
              {roles.data.map((role) => (
                <td key={role.id} className="text-center">
                  {role.permissions.includes(permission) ? (
                    <Check size={16} className="mx-auto text-accent" aria-label="Sí" />
                  ) : (
                    <span className="sr-only">No</span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}

function CategoryDialog({
  category,
  parents,
  onClose,
}: {
  category?: Category
  parents: Category[]
  onClose: () => void
}) {
  const [name, setName] = useState(category?.name ?? '')
  const [parent, setParent] = useState(category?.parent_id ?? '')
  const [priority, setPriority] = useState<Priority>(category?.default_priority ?? 'medium')
  const [active, setActive] = useState(category?.is_active ?? true)
  const save = useSave<undefined>(
    'categories',
    () =>
      category
        ? api(`/incident-categories/${category.id}`, {
            method: 'PATCH',
            body: { name, default_priority: priority, is_active: active },
          })
        : api('/incident-categories', {
            method: 'POST',
            body: { name, parent_id: parent || null, default_priority: priority },
          }),
    category ? 'Categoría actualizada' : 'Categoría creada',
  )
  return (
    <Dialog
      title={category ? 'Editar categoría' : 'Crear categoría'}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Descartar</Button>
          <Button type="submit" form="category-form" variant="primary" busy={save.isPending}>
            {category ? 'Guardar cambios' : 'Crear categoría'}
          </Button>
        </>
      }
    >
      <form
        id="category-form"
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(undefined, { onSuccess: onClose })
        }}
      >
        <Field label="Nombre" error={fieldErrors(save.error).name}>
          <input
            className="field"
            required
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        {!category && (
          <Field label="Pertenece a">
            <select
              className="field"
              value={parent}
              onChange={(event) => setParent(event.target.value)}
            >
              <option value="">Es una categoría principal</option>
              {parents.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Prioridad inicial" hint="Se propone al registrar un incidente.">
          <select
            className="field"
            value={priority}
            onChange={(event) => setPriority(event.target.value as Priority)}
          >
            {PRIORITIES.map((item) => (
              <option key={item} value={item}>
                {priorityLabel[item]}
              </option>
            ))}
          </select>
        </Field>
        {category && (
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="accent-accent"
              checked={active}
              onChange={(event) => setActive(event.target.checked)}
            />
            Disponible para nuevos incidentes
          </label>
        )}
        <ErrorNote error={save.error} />
      </form>
    </Dialog>
  )
}

function Categories({ editable }: { editable: boolean }) {
  const categories = useCategories()
  const [dialog, setDialog] = useState<{ category?: Category } | null>(null)
  if (categories.isPending) return <Skeletons />
  if (categories.isError) return <ErrorNote error={categories.error} />
  const parents = categories.data.filter((item) => !item.parent_id)
  const row = (item: Category, child: boolean) => (
    <tr key={item.id}>
      <td className={child ? 'pl-8!' : 'font-medium'}>{item.name}</td>
      <td>
        <PriorityTag priority={item.default_priority} />
      </td>
      <td>{item.is_active ? 'En uso' : 'Oculta'}</td>
      {editable && (
        <td className="text-right">
          <Button onClick={() => setDialog({ category: item })}>Editar</Button>
        </td>
      )}
    </tr>
  )
  return (
    <>
      {editable && (
        <div className="flex justify-end p-3">
          <Button variant="primary" onClick={() => setDialog({})}>
            <Plus size={16} aria-hidden /> Crear categoría
          </Button>
        </div>
      )}
      <table className="grid-table">
        <thead>
          <tr>
            <th>Categoría</th>
            <th>Prioridad inicial</th>
            <th>Estado</th>
            {editable && (
              <th>
                <span className="sr-only">Acciones</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {parents.flatMap((parent) => [
            row(parent, false),
            ...categories.data
              .filter((item) => item.parent_id === parent.id)
              .map((item) => row(item, true)),
          ])}
        </tbody>
      </table>
      {dialog && (
        <CategoryDialog
          category={dialog.category}
          parents={parents}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  )
}

function describeAgent(agent: string | null): string {
  if (!agent) return 'Desconocido'
  const browser = ['Edg', 'Firefox', 'Chrome', 'Safari'].find((name) => agent.includes(name))
  const system = ['Windows', 'Android', 'iPhone', 'Mac OS', 'Linux'].find((name) =>
    agent.includes(name),
  )
  return (
    [browser === 'Edg' ? 'Edge' : browser, system].filter(Boolean).join(' en ') || 'Otro cliente'
  )
}

function Sessions({ editable }: { editable: boolean }) {
  const { timeZone } = useSession()
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: () => api<Session[]>('/sessions') })
  const revoke = useSave<string>(
    'sessions',
    (id) => api(`/sessions/${id}`, { method: 'DELETE' }),
    'Sesión cerrada',
  )
  if (sessions.isPending) return <Skeletons />
  if (sessions.isError) return <ErrorNote error={sessions.error} />
  return (
    <>
      <ErrorNote error={revoke.error} />
      <table className="grid-table">
        <thead>
          <tr>
            <th>Persona</th>
            <th>Navegador</th>
            <th>Dirección IP</th>
            <th>Inicio</th>
            <th>Última actividad</th>
            {editable && (
              <th>
                <span className="sr-only">Acciones</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {sessions.data.map((session) => (
            <tr key={session.id}>
              <td className="font-medium">{session.user_name}</td>
              <td title={session.user_agent ?? undefined}>{describeAgent(session.user_agent)}</td>
              <td>{session.ip}</td>
              <td>{formatDateTime(session.created_at, timeZone)}</td>
              <td>{formatDateTime(session.last_seen_at, timeZone)}</td>
              {editable && (
                <td className="text-right">
                  {session.is_current ? (
                    <span className="text-muted">Esta sesión</span>
                  ) : (
                    <Button
                      busy={revoke.isPending && revoke.variables === session.id}
                      onClick={() => revoke.mutate(session.id)}
                    >
                      Cerrar sesión
                    </Button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}

const AUDIT_GROUPS: [string, string][] = [
  ['', 'Todas las acciones'],
  ['auth.', 'Ingresos'],
  ['incident.', 'Incidentes'],
  ['dispatch.', 'Despacho'],
  ['analytics.', 'Informes'],
  ['resource.', 'Recursos'],
  ['shift.', 'Turnos'],
  ['user.', 'Cuentas'],
  ['category.', 'Categorías'],
  ['community_request.', 'Solicitudes'],
  ['staff.', 'Personal'],
  ['sector.', 'Sectores'],
  ['place.', 'Lugares'],
  ['organization.', 'Municipio'],
]

function AuditLog() {
  const { timeZone } = useSession()
  const [action, setAction] = useState('')
  const [page, setPage] = useState(1)
  const audit = useQuery({
    queryKey: ['audit', action, page],
    queryFn: () => api<Page<Audit>>('/audit', { params: { action, page, size: 50 } }),
    placeholderData: (previous) => previous,
  })
  if (audit.isPending) return <Skeletons />
  if (audit.isError) return <ErrorNote error={audit.error} />
  const { items, total } = audit.data
  return (
    <>
      <div className="flex items-center gap-3 p-3">
        <select
          className="field w-auto"
          aria-label="Tipo de acción"
          value={action}
          onChange={(event) => {
            setAction(event.target.value)
            setPage(1)
          }}
        >
          {AUDIT_GROUPS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <p className="text-muted">{total.toLocaleString('es-CL')} registros</p>
        <div className="ml-auto flex gap-2">
          <Button disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Anterior
          </Button>
          <Button disabled={page * 50 >= total} onClick={() => setPage(page + 1)}>
            Siguiente
          </Button>
        </div>
      </div>
      <table className="grid-table">
        <thead>
          <tr>
            <th>Fecha</th>
            <th>Persona</th>
            <th>Acción</th>
            <th>Detalle</th>
            <th>Dirección IP</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td className="whitespace-nowrap">{formatDateTime(item.created_at, timeZone)}</td>
              <td>{item.actor_name}</td>
              <td>{auditActionLabel[item.action] ?? item.action}</td>
              <td className="break-words text-muted">
                {Object.entries(item.details)
                  .map(([key, value]) => `${key}: ${String(value)}`)
                  .join(', ')}
              </td>
              <td>{item.ip}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}

type Tab = 'users' | 'roles' | 'municipality' | 'territory' | 'categories' | 'sessions' | 'audit'

export default function AdminPage() {
  const { can } = useSession()
  const demo = useMeta().data?.demo_mode ?? false
  const tabs: { id: Tab; label: string; allowed: boolean }[] = [
    { id: 'users', label: 'Cuentas', allowed: can('users.read') },
    { id: 'roles', label: 'Roles', allowed: can('users.read') },
    {
      id: 'municipality',
      label: can('platform.manage') ? 'Municipios' : 'Municipio',
      allowed: can('settings.manage', 'platform.manage'),
    },
    { id: 'territory', label: 'Territorio', allowed: can('territory.manage') },
    { id: 'categories', label: 'Categorías', allowed: can('settings.manage') },
    { id: 'sessions', label: 'Sesiones', allowed: can('users.read') },
    { id: 'audit', label: 'Auditoría', allowed: can('audit.read') },
  ]
  const available = tabs.filter((item) => item.allowed)
  const [tab, setTab] = useState<Tab>(available[0]?.id ?? 'users')
  const manages = can('users.manage', 'settings.manage', 'platform.manage')
  return (
    <div className="flex h-full flex-col bg-panel">
      <h1 className="px-4 pt-3 pb-1 text-lg font-semibold">Administración</h1>
      <Tabs label="Secciones" value={tab} onChange={setTab} items={available} />
      {demo && manages && tab !== 'territory' && (
        <p className="border-b border-line bg-raised px-4 py-2">
          Las cuentas y la configuración son de solo lectura en la demostración.
        </p>
      )}
      <div className="min-h-0 flex-1 overflow-auto">
        {tab === 'users' && <Users editable={!demo && can('users.manage')} />}
        {tab === 'roles' && <Roles />}
        {tab === 'municipality' && (
          <Suspense fallback={<Skeletons />}>
            <Municipalities editable={!demo} />
          </Suspense>
        )}
        {tab === 'territory' && (
          <Suspense fallback={<Skeletons />}>
            <TerritoryEditor />
          </Suspense>
        )}
        {tab === 'categories' && <Categories editable={!demo && can('settings.manage')} />}
        {tab === 'sessions' && <Sessions editable={!demo && can('users.manage')} />}
        {tab === 'audit' && <AuditLog />}
      </div>
    </div>
  )
}
