"""Fictional content for the public demo. People and events are invented; the streets are real."""

from dataclasses import dataclass

from app.modules.incidents.models import Priority


@dataclass(frozen=True)
class DemoTown:
    slug: str
    name: str
    lng: float
    lat: float
    units: int
    history_per_day: float


# Named after the area, not after its municipality: nothing here comes from that institution.
TOWNS = (
    DemoTown("santiago-centro", "Santiago Centro", -70.6510, -33.4500, 10, 8.0),
    DemoTown("providencia", "Providencia", -70.6090, -33.4310, 5, 3.0),
)

CATEGORIES: tuple[tuple[str, Priority, float, tuple[str, ...]], ...] = (
    (
        "Ruidos molestos",
        Priority.LOW,
        0.26,
        ("Fiesta o reunión", "Obra fuera de horario", "Alarma"),
    ),
    (
        "Convivencia vecinal",
        Priority.MEDIUM,
        0.17,
        ("Conflicto entre vecinos", "Mascotas", "Comercio"),
    ),
    (
        "Tránsito",
        Priority.HIGH,
        0.20,
        ("Vehículo mal estacionado", "Colisión sin lesionados", "Semáforo apagado"),
    ),
    (
        "Infraestructura pública",
        Priority.MEDIUM,
        0.18,
        ("Luminaria apagada", "Bache", "Señalética dañada"),
    ),
    (
        "Asistencia comunitaria",
        Priority.HIGH,
        0.12,
        ("Persona mayor sola", "Orientación", "Persona desorientada"),
    ),
    (
        "Emergencia",
        Priority.CRITICAL,
        0.07,
        ("Principio de incendio", "Caída de árbol", "Fuga de agua mayor"),
    ),
)

DESCRIPTIONS: dict[str, tuple[str, ...]] = {
    "Ruidos molestos": (
        "Música a alto volumen desde una vivienda. Es la segunda llamada de la noche.",
        "Trabajos de construcción con maquinaria fuera del horario permitido.",
        "Alarma de un local comercial activa hace más de media hora.",
    ),
    "Convivencia vecinal": (
        "Discusión entre vecinos por el uso de un espacio común. Sin agresiones.",
        "Perro suelto en la entrada de un pasaje. Los vecinos piden orientación.",
        "Puesto ambulante bloquea el acceso a un edificio.",
    ),
    "Tránsito": (
        "Vehículo estacionado frente a una rampa de acceso universal.",
        "Choque menor entre dos autos. No hay lesionados y ocupan una pista.",
        "Semáforo apagado en un cruce con alto flujo de peatones.",
    ),
    "Infraestructura pública": (
        "Tres luminarias apagadas en la misma cuadra.",
        "Bache profundo en la pista derecha. Los autos lo esquivan hacia la otra pista.",
        "Señal de pare caída después del viento de anoche.",
    ),
    "Asistencia comunitaria": (
        "Persona mayor pide ayuda para volver a su domicilio.",
        "Vecina solicita acompañamiento mientras llega su familia.",
        "Persona desorientada en el paradero. Está tranquila y conversa.",
    ),
    "Emergencia": (
        "Humo visible desde una bodega. Se avisó a Bomberos.",
        "Árbol caído sobre la calzada, bloquea ambas pistas.",
        "Rotura de matriz con inundación de la vereda.",
    ),
}

# Invented, so that no real neighbourhood council appears to have asked for anything.
NEIGHBORHOODS = (
    "Los Aromos del Sur",
    "Las Tejas Rojas",
    "Cuatro Acequias",
    "El Parrón Viejo",
    "Molino del Alba",
    "Las Bandurrias",
)

CLOSING_REASONS = (
    "Situación normalizada en el lugar.",
    "Se conversó con las partes y aceptaron la solución.",
    "Se derivó la reparación al departamento de operaciones.",
    "Se entregó orientación y no se requieren más gestiones.",
)

STAFF = (
    ("Camila Orellana", "Inspectora municipal"),
    ("Diego Pizarro", "Conductor"),
    ("Fernanda Lagos", "Patrullera"),
    ("Matías Henríquez", "Patrullero"),
    ("Javiera Soto", "Inspectora municipal"),
    ("Cristóbal Vidal", "Conductor"),
    ("Antonia Rebolledo", "Mediadora comunitaria"),
    ("Sebastián Godoy", "Patrullero"),
    ("Valentina Parra", "Conductora"),
    ("Ignacio Farías", "Patrullero"),
    ("Constanza Leiva", "Patrullera"),
    ("Benjamín Salas", "Inspector municipal"),
    ("Daniela Cáceres", "Mediadora comunitaria"),
    ("Rodrigo Yáñez", "Conductor"),
    ("Francisca Toro", "Patrullera"),
    ("Gabriel Muñoz", "Patrullero"),
    ("Isidora Pinto", "Inspectora municipal"),
    ("Joaquín Araya", "Conductor"),
)

POINTS_OF_INTEREST = (
    ("Oficina municipal de la demostración", "municipal"),
    ("Consultorio Las Bandurrias", "health"),
    ("Escuela Molino del Alba", "school"),
    ("Liceo Cuatro Acequias", "school"),
    ("Sede vecinal Las Tejas Rojas", "community"),
    ("Centro de mayores Los Aromos", "community"),
)
