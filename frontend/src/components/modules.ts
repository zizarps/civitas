import {
  CalendarDays,
  ChartColumn,
  ClipboardList,
  RadioTower,
  Settings2,
  Truck,
  UsersRound,
  type LucideIcon,
} from 'lucide-react'
import type { Me, Permission } from '../api/types'

export type ModulePath =
  | '/operaciones'
  | '/incidentes'
  | '/recursos'
  | '/turnos'
  | '/comunidad'
  | '/estadisticas'
  | '/administracion'

interface Module {
  path: ModulePath
  label: string
  icon: LucideIcon
  /** Second key of the "g" shortcut. */
  key: string
  permissions: Permission[]
}

export const MODULES: Module[] = [
  {
    path: '/operaciones',
    label: 'Operaciones',
    icon: RadioTower,
    key: 'o',
    permissions: ['operations.read'],
  },
  {
    path: '/incidentes',
    label: 'Incidentes',
    icon: ClipboardList,
    key: 'i',
    permissions: ['incidents.read', 'incidents.read_assigned'],
  },
  {
    path: '/recursos',
    label: 'Recursos',
    icon: Truck,
    key: 'r',
    permissions: ['resources.read'],
  },
  {
    path: '/turnos',
    label: 'Turnos',
    icon: CalendarDays,
    key: 't',
    permissions: ['shifts.read'],
  },
  {
    path: '/comunidad',
    label: 'Comunidad',
    icon: UsersRound,
    key: 'c',
    permissions: ['community.read'],
  },
  {
    path: '/estadisticas',
    label: 'Estadísticas',
    icon: ChartColumn,
    key: 'e',
    permissions: ['analytics.read'],
  },
  {
    path: '/administracion',
    label: 'Administración',
    icon: Settings2,
    key: 'a',
    permissions: [
      'users.read',
      'audit.read',
      'settings.manage',
      'territory.manage',
      'platform.manage',
    ],
  },
]

export function homeFor(me: Me): string {
  const home = MODULES.find((module) =>
    module.permissions.some((permission) => me.permissions.includes(permission)),
  )
  return home?.path ?? '/sin-acceso'
}
