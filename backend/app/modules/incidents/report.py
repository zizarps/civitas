"""One incident as a document, with everything that was recorded about it."""

from datetime import datetime
from typing import Any

from reportlab.platypus import Flowable, KeepTogether, Spacer

from app.core import pdf
from app.core.pdf import Letterhead, text
from app.modules.dispatch.models import AssignmentStatus
from app.modules.incidents.models import IncidentSource, IncidentStatus, Priority
from app.modules.incidents.schemas import IncidentDetail, TimelineEntry
from app.modules.incidents.service import TIMELINE_LIMIT

PRIORITIES = {
    Priority.CRITICAL: "Crítica",
    Priority.HIGH: "Alta",
    Priority.MEDIUM: "Media",
    Priority.LOW: "Baja",
}
STATUSES = {
    IncidentStatus.RECEIVED: "Recibido",
    IncidentStatus.PENDING: "Pendiente",
    IncidentStatus.ASSIGNED: "Asignado",
    IncidentStatus.IN_PROGRESS: "En atención",
    IncidentStatus.REFERRED: "Derivado",
    IncidentStatus.RESOLVED: "Resuelto",
    IncidentStatus.CANCELLED: "Cancelado",
    IncidentStatus.ADMIN_CLOSED: "Cerrado administrativamente",
}
SOURCES = {
    IncidentSource.PHONE: "Teléfono",
    IncidentSource.PATROL: "Patrullaje",
    IncidentSource.CAMERA: "Cámara",
    IncidentSource.WEB: "Sitio web",
    IncidentSource.IN_PERSON: "Presencial",
}
ASSIGNMENTS = {
    AssignmentStatus.PENDING: "Sin confirmar",
    AssignmentStatus.ACKNOWLEDGED: "Confirmada",
    AssignmentStatus.EN_ROUTE: "En camino",
    AssignmentStatus.ON_SCENE: "En el lugar",
    AssignmentStatus.COMPLETED: "Terminada",
    AssignmentStatus.RELEASED: "Liberada",
}
FIELDS = {
    "category": "categoría",
    "subcategory": "subcategoría",
    "priority": "prioridad",
    "description": "descripción",
    "address": "dirección",
    "location": "ubicación",
    "assignee": "responsable",
}
EVENTS = {
    "created": "Incidente registrado",
    "note": "Observación",
    "action": "Actuación",
    "attachment_added": "Archivo agregado: {filename}",
    "unit_assigned": "{resource} asignada",
    "unit_acknowledged": "{resource} confirmó la recepción",
    "unit_en_route": "{resource} va en camino",
    "unit_on_scene": "{resource} llegó al lugar",
    "unit_completed": "{resource} terminó la atención",
    "unit_released": "{resource} fue liberada",
}


def describe(entry: TimelineEntry) -> str:
    """The same line the interface shows (`describeEvent` in the frontend)."""
    if entry.kind == "updated":
        return "Se actualizó " + ", ".join(FIELDS.get(name, name) for name in entry.details)
    if entry.kind == "status_changed":
        return f"Pasó a {STATUSES[IncidentStatus(entry.details['to'])].lower()}"
    return EVENTS.get(entry.kind, entry.kind).format_map(
        {"resource": "La unidad", "filename": "", **entry.details}
    )


def _facts(incident: IncidentDetail, head: Letterhead) -> Flowable:
    def after(moment: datetime | None) -> str:
        if moment is None:
            return "Sin datos"
        return pdf.minutes((moment - incident.reported_at).total_seconds() / 60)

    facts = [
        ("Prioridad", PRIORITIES[incident.priority]),
        ("Estado", STATUSES[incident.status]),
        ("Categoría", incident.category.name),
        ("Origen", SOURCES[incident.source]),
        ("Dirección", incident.address or "Sin dirección de referencia"),
        ("Sector", incident.sector.name if incident.sector else "Fuera de los sectores"),
        ("Coordenadas", f"{incident.lat:.6f}, {incident.lng:.6f}"),
        ("Responsable", incident.assignee.full_name if incident.assignee else "Sin responsable"),
        ("Reportado", head.moment(incident.reported_at)),
        ("Cerrado", head.moment(incident.closed_at) if incident.closed_at else "Sigue abierto"),
        ("Hasta asignar", after(incident.assigned_at)),
        ("Hasta llegar", after(incident.attended_at)),
    ]
    cells = [[text(name, pdf.NOTE), text(value)] for name, value in facts]
    return pdf.grid(
        [left + right for left, right in zip(cells[::2], cells[1::2], strict=True)],
        [pdf.WIDTH * part for part in (0.14, 0.38, 0.14, 0.34)],
        header=False,
    )


def _units(incident: IncidentDetail, head: Letterhead) -> list[Flowable]:
    if not incident.assignments:
        return [text("No se asignaron unidades.")]
    rows: list[list[Any]] = [
        [
            text(name, pdf.NOTE)
            for name in ("Unidad", "Asignada", "Confirmada", "Llegada", "Término", "Estado")
        ]
    ]
    notes: list[Flowable] = []
    for item in reversed(incident.assignments):
        moments = (item.created_at, item.acknowledged_at, item.arrived_at, item.ended_at)
        rows.append(
            [
                text(f"{item.resource.code} {item.resource.name}"),
                *(text(head.time(moment) if moment else "Sin datos") for moment in moments),
                text(ASSIGNMENTS[item.status]),
            ]
        )
        notes.append(text(f"{item.resource.code}: asignada por {item.assigned_by_name}", pdf.NOTE))
        if item.notes:
            notes.append(text(item.notes))
    widths = [pdf.WIDTH * part for part in (0.22, 0.16, 0.16, 0.16, 0.16, 0.14)]
    return [pdf.grid(rows, widths), Spacer(0, 4), *notes]


def _entry(entry: TimelineEntry, head: Letterhead) -> list[Flowable]:
    when = text(f"{head.moment(entry.created_at)}, {entry.actor_name}", pdf.NOTE)
    opening = KeepTogether([text(describe(entry), pdf.STRONG), when])
    # Kept out of the block above: a long message may take more than a page.
    return [opening, *([text(entry.message)] if entry.message else []), Spacer(0, 6)]


def title(incident: IncidentDetail) -> str:
    return incident.subcategory.name if incident.subcategory else incident.category.name


def story(incident: IncidentDetail, head: Letterhead) -> list[Flowable]:
    parts: list[Flowable] = [
        _facts(incident, head),
        text("Descripción", pdf.HEADING),
        text(incident.description),
    ]
    if incident.closure_reason:
        parts += [text("Motivo de cierre", pdf.HEADING), text(incident.closure_reason)]
    parts += [text("Unidades", pdf.HEADING), *_units(incident, head)]
    parts.append(text("Historial", pdf.HEADING))
    if len(incident.timeline) == TIMELINE_LIMIT:
        parts.append(text(f"Solo los {TIMELINE_LIMIT} registros más recientes.", pdf.NOTE))
    for entry in reversed(incident.timeline):
        parts += _entry(entry, head)
    if incident.attachments:
        parts.append(text("Archivos", pdf.HEADING))
        parts += [
            text(f"{item.filename} ({max(1, round(item.size / 1024))} KB)")
            for item in incident.attachments
        ]
        parts.append(text("Los archivos se descargan desde CIVITAS.", pdf.CAPTION))
    return parts
