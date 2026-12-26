"""Fictional content for the public demo. Names, addresses and events are invented."""

from dataclasses import dataclass

from app.modules.incidents.models import Priority


@dataclass(frozen=True)
class DemoTown:
    slug: str
    name: str
    lng: float
    lat: float
    coastal: bool
    sectors: tuple[str, ...]
    units: int
    history_per_day: float


# Both towns sit in the open Pacific, hundreds of kilometres from the coast, so that no
# position can be mistaken for a real place. app/demo/city.py draws their streets.
TOWNS = (
    DemoTown(
        "valle-aurora",
        "Municipalidad de Valle Aurora",
        -81.4000,
        -35.4000,
        False,
        ("Estación", "Centro Cívico", "Las Acequias", "Los Avellanos", "Parque Sur", "El Molino"),
        10,
        8.0,
    ),
    DemoTown(
        "puerto-lenga",
        "Municipalidad de Puerto Lenga",
        -82.6000,
        -36.6000,
        True,
        ("Costanera", "Plaza Vieja", "Alto Lenga", "Los Coigües", "Santa Emilia", "La Vega"),
        5,
        3.0,
    ),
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

AVENUES = (
    "Av. Los Aromos",
    "Av. Presidente Aurora",
    "Av. Estación Norte",
    "Av. Cuatro Acequias",
    "Av. del Valle",
    "Av. Las Bandurrias",
    "Av. Circunvalación",
    "Av. El Sauzal",
    "Av. Los Castaños",
    "Av. Las Camelias",
    "Av. Puente Viejo",
    "Av. La Greda",
    "Av. Tres Esquinas",
    "Av. Los Copihues",
)

STREET_WORDS = (
    *("El Boldo", "Las Tejas", "Molino Viejo", "Las Rosas", "El Quillay", "Los Maitenes"),
    *("Los Canelos", "El Peumo", "Las Araucarias", "Los Arrayanes", "El Litre", "Los Ulmos"),
    *("Las Lengas", "Los Radales", "El Tineo", "Las Pataguas", "Los Mañíos", "El Avellano"),
    *("Las Quilas", "El Notro", "Las Fucsias", "Los Lirios", "Las Violetas", "Los Jazmines"),
    *("Las Dalias", "El Romero", "La Menta", "Los Cardos", "Las Amapolas", "El Trébol"),
    *("Los Zorzales", "Las Loicas", "El Chercán", "Los Queltehues", "Las Tencas", "El Tiuque"),
    *("Las Garzas", "Los Chincoles", "El Picaflor", "Las Golondrinas", "El Pidén", "Los Choroyes"),
    *("El Herrero", "Los Carpinteros", "Las Tejedoras", "El Alfarero", "Los Panaderos"),
    *("El Arriero", "Las Lavanderas", "Los Talabarteros", "El Relojero", "Los Canteros"),
    *("La Noria", "El Granero", "La Trilla", "El Parrón", "La Vertiente", "El Remanso"),
    *("La Quebrada", "El Mirador", "Las Lomas", "El Estero", "Los Guijarros", "La Pirca"),
    *("El Durazno", "Los Ciruelos", "Las Higueras", "El Membrillo", "Los Nogales", "El Olivo"),
    *("Los Cerezos", "El Granado", "Las Moras", "El Naranjo", "Los Almendros", "El Laurel"),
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
    ("Edificio consistorial", "municipal"),
    ("Consultorio Las Acequias", "health"),
    ("Escuela República del Valle", "school"),
    ("Liceo Bicentenario Aurora", "school"),
    ("Sede vecinal Los Avellanos", "community"),
    ("Centro del adulto mayor", "community"),
    ("Compañía de Bomberos N.° 2", "emergency"),
    ("Parque Sur", "park"),
)
