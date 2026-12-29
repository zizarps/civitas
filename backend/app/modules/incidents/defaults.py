"""The categories a municipality starts with. Each one renames, hides or adds its own later."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.incidents.models import IncidentCategory, Priority

STANDARD_CATEGORIES: tuple[tuple[str, Priority, tuple[str, ...]], ...] = (
    ("Ruidos molestos", Priority.LOW, ("Fiesta o reunión", "Obra fuera de horario", "Alarma")),
    (
        "Convivencia vecinal",
        Priority.MEDIUM,
        ("Conflicto entre vecinos", "Mascotas", "Comercio"),
    ),
    (
        "Tránsito",
        Priority.HIGH,
        ("Vehículo mal estacionado", "Colisión sin lesionados", "Semáforo apagado"),
    ),
    (
        "Infraestructura pública",
        Priority.MEDIUM,
        ("Luminaria apagada", "Bache", "Señalética dañada"),
    ),
    (
        "Asistencia comunitaria",
        Priority.HIGH,
        ("Persona mayor sola", "Orientación", "Persona desorientada"),
    ),
    (
        "Emergencia",
        Priority.CRITICAL,
        ("Principio de incendio", "Caída de árbol", "Fuga de agua mayor"),
    ),
)


async def add_standard_categories(
    db: AsyncSession, organization_id: uuid.UUID
) -> dict[str, tuple[IncidentCategory, list[IncidentCategory]]]:
    result = {}
    for name, priority, children in STANDARD_CATEGORIES:
        parent = IncidentCategory(
            organization_id=organization_id, name=name, default_priority=priority
        )
        db.add(parent)
        await db.flush()
        subcategories = [
            IncidentCategory(
                organization_id=organization_id,
                parent_id=parent.id,
                name=child,
                default_priority=priority,
            )
            for child in children
        ]
        db.add_all(subcategories)
        result[name] = (parent, subcategories)
    await db.flush()
    return result
