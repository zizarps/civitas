import type {
  AssignmentStatus,
  CommunityOrganization,
  InfrastructureTopic,
  RequestKind,
  RequestStatus,
  IncidentSource,
  IncidentStatus,
  LogKind,
  PlaceKind,
  NotificationKind,
  Priority,
  ResourceKind,
  ResourceStatus,
  Timezone,
} from '../api/types'
import { formatDay } from './time'

export const PRIORITIES: Priority[] = ['critical', 'high', 'medium', 'low']

export const priorityLabel: Record<Priority, string> = {
  critical: 'Crítica',
  high: 'Alta',
  medium: 'Media',
  low: 'Baja',
}

export const statusLabel: Record<IncidentStatus, string> = {
  received: 'Recibido',
  pending: 'Pendiente',
  assigned: 'Asignado',
  in_progress: 'En atención',
  referred: 'Derivado',
  resolved: 'Resuelto',
  cancelled: 'Cancelado',
  admin_closed: 'Cerrado administrativamente',
}

export const STATUSES = Object.keys(statusLabel) as IncidentStatus[]
export const FINAL_STATUSES: IncidentStatus[] = ['resolved', 'cancelled', 'admin_closed']

/** The button that leads to each status. */
export const statusAction: Record<IncidentStatus, string> = {
  received: 'Marcar recibido',
  pending: 'Dejar pendiente',
  assigned: 'Asignar',
  in_progress: 'Iniciar atención',
  referred: 'Derivar',
  resolved: 'Resolver',
  cancelled: 'Cancelar incidente',
  admin_closed: 'Cerrar administrativamente',
}

export const sourceLabel: Record<IncidentSource, string> = {
  phone: 'Teléfono',
  patrol: 'Patrullaje',
  camera: 'Cámara',
  web: 'Sitio web',
  in_person: 'Presencial',
}

export const assignmentLabel: Record<AssignmentStatus, string> = {
  pending: 'Sin confirmar',
  acknowledged: 'Confirmada',
  en_route: 'En camino',
  on_scene: 'En el lugar',
  completed: 'Terminada',
  released: 'Liberada',
}

export const assignmentAction: Partial<Record<AssignmentStatus, [AssignmentStatus, string]>> = {
  pending: ['acknowledged', 'Confirmar recepción'],
  acknowledged: ['en_route', 'Informar en camino'],
  en_route: ['on_scene', 'Informar llegada'],
  on_scene: ['completed', 'Terminar atención'],
}

export const resourceStatusLabel: Record<ResourceStatus, string> = {
  available: 'Disponible',
  assigned: 'Asignado',
  on_scene: 'En el lugar',
  maintenance: 'En mantención',
  out_of_service: 'Fuera de servicio',
}

export const resourceKindLabel: Record<ResourceKind, string> = {
  vehicle: 'Vehículo',
  motorcycle: 'Motocicleta',
  foot_team: 'Patrulla a pie',
}

export const logKindLabel: Record<LogKind, string> = {
  status: 'Estado',
  odometer: 'Kilometraje',
  maintenance: 'Mantención',
  activity: 'Actividad',
  novelty: 'Novedad',
}

export const notificationKindLabel: Record<NotificationKind, string> = {
  critical_incident: 'Incidentes críticos',
  assignment: 'Asignaciones de mi unidad',
  incident_closed: 'Cierre de incidentes a mi cargo',
}

export const requestKindLabel: Record<RequestKind, string> = {
  assistance: 'Solicitud de asistencia',
  neighborhood: 'Requerimiento vecinal',
  infrastructure: 'Problema de infraestructura',
}

export const topicLabel: Record<InfrastructureTopic, string> = {
  lighting: 'Alumbrado',
  roads: 'Calzadas y veredas',
  signage: 'Señalización',
  green_areas: 'Áreas verdes',
  water: 'Agua y alcantarillado',
  waste: 'Basura y escombros',
  other: 'Otro',
}

export const requestStatusLabel: Record<RequestStatus, string> = {
  received: 'Recibida',
  referred: 'Derivada',
  in_progress: 'En gestión',
  resolved: 'Resuelta',
  rejected: 'Rechazada',
}

export const requestAction: Record<RequestStatus, string> = {
  received: 'Marcar recibida',
  referred: 'Derivar',
  in_progress: 'Iniciar gestión',
  resolved: 'Resolver',
  rejected: 'Rechazar',
}

export const timezoneLabel: Record<Timezone, string> = {
  'America/Santiago': 'Chile continental',
  'America/Punta_Arenas': 'Aysén y Magallanes',
  'Pacific/Easter': 'Isla de Pascua',
}

export const organizationKindLabel: Record<CommunityOrganization['kind'], string> = {
  neighborhood_council: 'Junta de vecinos',
  safety_committee: 'Comité de seguridad',
  seniors_club: 'Club de adulto mayor',
  sports_club: 'Club deportivo',
  other: 'Otra',
}

const requestFieldLabel: Record<string, string> = {
  kind: 'tipo',
  topic: 'tema',
  subject: 'asunto',
  description: 'descripción',
  address: 'dirección',
  contact: 'contacto',
  sector_id: 'sector',
  community_organization_id: 'organización',
}

export function describeRequestEvent(kind: string, details: Record<string, unknown>): string {
  switch (kind) {
    case 'created':
      return 'Solicitud registrada'
    case 'updated':
      return `Se actualizó ${(details.fields as string[])
        .map((field) => requestFieldLabel[field] ?? field)
        .join(', ')}`
    case 'status_changed':
      return details.department
        ? `Derivada a ${String(details.department)}`
        : `Pasó a ${(requestStatusLabel[details.to as RequestStatus] ?? String(details.to)).toLowerCase()}`
    case 'note':
      return 'Observación'
    case 'commitment':
      return `Compromiso para el ${formatDay(String(details.due_on))}`
    case 'rated':
      return `Evaluación: ${String(details.score)} de 5`
    default:
      return kind
  }
}

const fieldLabel: Record<string, string> = {
  category: 'categoría',
  subcategory: 'subcategoría',
  priority: 'prioridad',
  description: 'descripción',
  address: 'dirección',
  location: 'ubicación',
  assignee: 'responsable',
}

/** One readable line for a timeline entry. */
export function describeEvent(kind: string, details: Record<string, unknown>): string {
  const unit = String(details.resource ?? 'La unidad')
  switch (kind) {
    case 'created':
      return 'Incidente registrado'
    case 'updated':
      return `Se actualizó ${Object.keys(details)
        .map((field) => fieldLabel[field] ?? field)
        .join(', ')}`
    case 'status_changed':
      return `Pasó a ${(statusLabel[details.to as IncidentStatus] ?? String(details.to)).toLowerCase()}`
    case 'note':
      return 'Observación'
    case 'action':
      return 'Actuación'
    case 'attachment_added':
      return `Archivo agregado: ${String(details.filename)}`
    case 'unit_assigned':
      return `${unit} asignada`
    case 'unit_acknowledged':
      return `${unit} confirmó la recepción`
    case 'unit_en_route':
      return `${unit} va en camino`
    case 'unit_on_scene':
      return `${unit} llegó al lugar`
    case 'unit_completed':
      return `${unit} terminó la atención`
    case 'unit_released':
      return `${unit} fue liberada`
    default:
      return kind
  }
}

export const placeKindLabel: Record<PlaceKind, string> = {
  municipal: 'Municipal',
  health: 'Salud',
  school: 'Educación',
  community: 'Comunidad',
  other: 'Otro',
}

/** An action missing here is shown with its internal name, never hidden. */
export const auditActionLabel: Record<string, string> = {
  'analytics.exported': 'Descargó un informe de estadísticas',
  'auth.login': 'Inició sesión',
  'auth.login_failed': 'Intento de ingreso fallido',
  'auth.logout': 'Cerró sesión',
  'auth.password_changed': 'Cambió su contraseña',
  'category.created': 'Creó una categoría',
  'category.updated': 'Cambió una categoría',
  'community_request.created': 'Registró una solicitud',
  'community_request.updated': 'Cambió una solicitud',
  'community_request.rated': 'Evaluó una solicitud',
  'department.created': 'Creó un departamento',
  'department.updated': 'Cambió un departamento',
  'dispatch.assigned': 'Asignó una unidad',
  'dispatch.acknowledged': 'Confirmó una asignación',
  'dispatch.en_route': 'Informó unidad en camino',
  'dispatch.on_scene': 'Informó llegada al lugar',
  'dispatch.completed': 'Terminó una atención',
  'dispatch.released': 'Liberó una unidad',
  'incident.created': 'Registró un incidente',
  'incident.updated': 'Editó un incidente',
  'incident.status_changed': 'Cambió el estado de un incidente',
  'incident.exported': 'Exportó incidentes',
  'incident.report_exported': 'Descargó la ficha de un incidente',
  'incident.attachment_added': 'Agregó un archivo',
  'incident.attachment_read': 'Descargó un archivo',
  'place.created': 'Agregó un lugar',
  'place.updated': 'Cambió un lugar',
  'place.deleted': 'Eliminó un lugar',
  'organization.created': 'Creó el municipio',
  'organization.updated': 'Cambió los datos del municipio',
  'platform.organization_entered': 'Entró al municipio',
  'resource.created': 'Agregó un recurso',
  'resource.updated': 'Cambió un recurso',
  'sector.created': 'Dibujó un sector',
  'sector.updated': 'Cambió un sector',
  'session.revoked': 'Cerró la sesión de otra persona',
  'shift.created': 'Creó un turno',
  'shift.updated': 'Cambió un turno',
  'shift.deleted': 'Eliminó un turno',
  'staff.created': 'Agregó a una persona',
  'staff.updated': 'Cambió la ficha de una persona',
  'user.created': 'Creó una cuenta',
  'user.updated': 'Cambió una cuenta',
}
