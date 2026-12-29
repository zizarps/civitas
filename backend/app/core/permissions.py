"""Permission catalogue and the default roles built from it."""

from enum import StrEnum


class Permission(StrEnum):
    OPERATIONS_READ = "operations.read"
    INCIDENTS_READ = "incidents.read"
    INCIDENTS_READ_ASSIGNED = "incidents.read_assigned"
    INCIDENTS_CREATE = "incidents.create"
    INCIDENTS_UPDATE = "incidents.update"
    INCIDENTS_CLOSE = "incidents.close"
    INCIDENTS_EXPORT = "incidents.export"
    DISPATCH_MANAGE = "dispatch.manage"
    DISPATCH_RESPOND = "dispatch.respond"
    RESOURCES_READ = "resources.read"
    RESOURCES_LOG = "resources.log"
    RESOURCES_MANAGE = "resources.manage"
    SHIFTS_READ = "shifts.read"
    SHIFTS_MANAGE = "shifts.manage"
    COMMUNITY_READ = "community.read"
    COMMUNITY_MANAGE = "community.manage"
    ANALYTICS_READ = "analytics.read"
    USERS_READ = "users.read"
    USERS_MANAGE = "users.manage"
    TERRITORY_MANAGE = "territory.manage"
    SETTINGS_MANAGE = "settings.manage"
    AUDIT_READ = "audit.read"
    PLATFORM_MANAGE = "platform.manage"


P = Permission

SUPERADMIN = "superadmin"
MUNICIPAL_ADMIN = "municipal_admin"

_OPERATOR = {
    P.OPERATIONS_READ,
    P.INCIDENTS_READ,
    P.INCIDENTS_CREATE,
    P.INCIDENTS_UPDATE,
    P.INCIDENTS_CLOSE,
    P.DISPATCH_MANAGE,
    P.RESOURCES_READ,
    P.RESOURCES_LOG,
    P.SHIFTS_READ,
    P.COMMUNITY_READ,
    P.COMMUNITY_MANAGE,
}
_SUPERVISOR = _OPERATOR | {
    P.INCIDENTS_EXPORT,
    P.RESOURCES_MANAGE,
    P.SHIFTS_MANAGE,
    P.ANALYTICS_READ,
}

DEFAULT_ROLES: dict[str, tuple[str, set[Permission]]] = {
    SUPERADMIN: ("Superadministrador", set(P) - {P.INCIDENTS_READ_ASSIGNED}),
    MUNICIPAL_ADMIN: (
        "Administrador municipal",
        set(P) - {P.PLATFORM_MANAGE, P.INCIDENTS_READ_ASSIGNED},
    ),
    "security_director": (
        "Director de seguridad",
        _SUPERVISOR | {P.USERS_READ, P.AUDIT_READ, P.TERRITORY_MANAGE},
    ),
    "supervisor": ("Supervisor", _SUPERVISOR),
    "operator": ("Operador de centro de operaciones", _OPERATOR),
    "agent": (
        "Agente municipal",
        {
            P.INCIDENTS_READ_ASSIGNED,
            P.DISPATCH_RESPOND,
            P.RESOURCES_LOG,
        },
    ),
    "analyst": (
        "Analista",
        {P.INCIDENTS_READ, P.INCIDENTS_EXPORT, P.ANALYTICS_READ},
    ),
    "auditor": (
        "Auditor",
        {P.INCIDENTS_READ, P.COMMUNITY_READ, P.ANALYTICS_READ, P.USERS_READ, P.AUDIT_READ},
    ),
}
