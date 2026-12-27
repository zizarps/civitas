"""Fictional requests, meetings and commitments for the demo."""

import random
import uuid
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.demo.city import city
from app.demo.data import NEIGHBORHOODS
from app.modules.community.models import (
    Commitment,
    CommunityOrganization,
    CommunityRequest,
    CommunityRequestEvent,
    Department,
    InfrastructureTopic,
    Meeting,
    MeetingKind,
    OrganizationKind,
    RequestCounter,
    RequestKind,
    RequestStatus,
)
from app.modules.geo.models import Sector

ZONE = ZoneInfo("America/Santiago")
OFFICER = "Paula Arancibia Demo"
HISTORY_DAYS = 120

DEPARTMENTS = (
    "Operaciones y alumbrado",
    "Tránsito",
    "Aseo y ornato",
    "Desarrollo comunitario",
    "Obras municipales",
    "Seguridad pública",
)

KIND_NAMES = (
    (OrganizationKind.NEIGHBORHOOD_COUNCIL, "Junta de vecinos {}"),
    (OrganizationKind.SAFETY_COMMITTEE, "Comité de seguridad {}"),
    (OrganizationKind.SENIORS_CLUB, "Club de adulto mayor {}"),
    (OrganizationKind.SPORTS_CLUB, "Club deportivo {}"),
)

T, K = InfrastructureTopic, RequestKind
# Kind, topic, subject, description, department, weight.
REQUESTS: tuple[tuple[RequestKind, InfrastructureTopic | None, str, str, int, int], ...] = (
    (
        K.INFRASTRUCTURE,
        T.LIGHTING,
        "Luminarias apagadas",
        "La cuadra queda a oscuras desde las nueve. Hay un paradero a mitad de calle.",
        0,
        9,
    ),
    (
        K.INFRASTRUCTURE,
        T.ROADS,
        "Hoyo en la calzada",
        "El hoyo creció con la última lluvia y las bicicletas pasan por la vereda.",
        4,
        6,
    ),
    (
        K.INFRASTRUCTURE,
        T.WASTE,
        "Microbasural en la esquina",
        "Se acumulan escombros y muebles. El camión no los retira.",
        2,
        6,
    ),
    (
        K.INFRASTRUCTURE,
        T.SIGNAGE,
        "Falta señal de pare",
        "La señal cayó y nadie sabe quién tiene la preferencia en el cruce.",
        1,
        3,
    ),
    (
        K.INFRASTRUCTURE,
        T.GREEN_AREAS,
        "Poda de árboles en la plaza",
        "Las ramas tapan las luces y tocan los cables.",
        2,
        4,
    ),
    (
        K.ASSISTANCE,
        None,
        "Visita a vecina que vive sola",
        "Pide orientación sobre los beneficios para personas mayores.",
        3,
        4,
    ),
    (
        K.ASSISTANCE,
        None,
        "Mediación por ruidos",
        "Dos familias aceptan conversar con un mediador.",
        3,
        3,
    ),
    (
        K.NEIGHBORHOOD,
        None,
        "Rondas a la salida del colegio",
        "Piden presencia municipal entre las 15:30 y las 16:30.",
        5,
        4,
    ),
    (
        K.NEIGHBORHOOD,
        None,
        "Lomo de toro frente a la sede",
        "Los autos pasan rápido y hay niños jugando en la tarde.",
        1,
        4,
    ),
    (
        K.NEIGHBORHOOD,
        None,
        "Uso de la multicancha",
        "Piden ordenar los horarios entre los clubes del sector.",
        3,
        2,
    ),
)

RESOLUTIONS = (
    "Trabajo terminado y revisado en terreno.",
    "Se coordinó con quien hizo la solicitud y quedó conforme.",
    "Quedó incorporado al programa del mes.",
)

MEETINGS = (
    # Days from today, hour, kind, title, attendance and minutes when already held.
    (3, 19, MeetingKind.MEETING, "Plan de iluminación del sector", None, None),
    (6, 11, MeetingKind.ACTIVITY, "Feria de prevención en la plaza", None, None),
    (11, 19, MeetingKind.MEETING, "Reunión mensual del comité de seguridad", None, None),
    (17, 16, MeetingKind.ACTIVITY, "Taller de seguridad para personas mayores", None, None),
    (
        -5,
        19,
        MeetingKind.MEETING,
        "Diagnóstico del entorno escolar",
        34,
        "Se revisaron los cruces cercanos al colegio. La comunidad pide rondas a la salida "
        "y una señal nueva en la esquina norte.",
    ),
    (
        -13,
        10,
        MeetingKind.ACTIVITY,
        "Limpieza comunitaria del borde del parque",
        58,
        "Se retiraron tres camionadas de residuos. Quedó pendiente instalar contenedores.",
    ),
    (
        -24,
        19,
        MeetingKind.MEETING,
        "Presentación del equipo de seguridad",
        41,
        "Se explicaron los canales de atención y los tiempos de respuesta.",
    ),
    (
        -38,
        18,
        MeetingKind.MEETING,
        "Reunión por ruidos en la multicancha",
        22,
        "Los clubes acordaron terminar a las 22:00 durante la semana.",
    ),
)

COMMITMENTS = (
    # Days from today, department, text, meeting it came from, whether it was met.
    (-3, 1, "Reponer la señal de pare de la esquina norte", 4, False),
    (4, 5, "Iniciar rondas a la salida del colegio", 4, False),
    (9, 2, "Instalar contenedores junto al parque", 5, False),
    (21, 0, "Entregar el catastro de luminarias apagadas", None, False),
    (-10, 3, "Enviar el calendario de uso de la multicancha", 7, True),
    (-16, 5, "Publicar los teléfonos de atención en las sedes", 6, True),
)


async def seed_community(
    db: AsyncSession, org_id: uuid.UUID, slug: str, sectors: list[Sector], *, main: bool
) -> None:
    rng, now, town = random.Random(f"community:{slug}"), utcnow(), city(slug)

    departments = [Department(organization_id=org_id, name=name) for name in DEPARTMENTS]
    organizations = [
        CommunityOrganization(
            organization_id=org_id,
            name=template.format(name),
            kind=kind,
            sector_id=sector.id,
            contact=f"contacto{number}@{slug}.example",
        )
        for number, (sector, name, (kind, template)) in enumerate(
            [
                (sector, name, item)
                for index, (sector, name) in enumerate(zip(sectors, NEIGHBORHOODS, strict=True))
                for item in (KIND_NAMES[0], KIND_NAMES[1 + index % 3])
            ],
            1,
        )
    ]
    db.add_all([*departments, *organizations])
    await db.flush()

    def day(offset: int, hour: int) -> datetime:
        date = now.astimezone(ZONE).date() + timedelta(days=offset)
        return datetime.combine(date, time(hour), tzinfo=ZONE)

    counters: dict[int, int] = {}
    requests: list[CommunityRequest] = []
    moments = sorted(
        now - timedelta(days=rng.uniform(0.1, HISTORY_DAYS)) for _ in range(84 if main else 26)
    )
    for moment in moments:
        kind, topic, subject, description, department, _ = rng.choices(
            REQUESTS, weights=[item[-1] for item in REQUESTS]
        )[0]
        # Two sectors gather most reports, so recurring problems show up.
        sector_index = rng.choices(range(len(sectors)), weights=(6, 2, 5, 2, 1, 1))[0]
        year = moment.astimezone(ZONE).year
        counters[year] = counters.get(year, 0) + 1
        age = (now - moment).days
        status = (
            rng.choices(
                (RequestStatus.RESOLVED, RequestStatus.REJECTED, RequestStatus.IN_PROGRESS),
                weights=(8, 1, 1),
            )[0]
            if age > 20
            else rng.choice(
                (RequestStatus.REFERRED, RequestStatus.IN_PROGRESS, RequestStatus.RESOLVED)
            )
            if age > 3
            else RequestStatus.RECEIVED
        )
        request = CommunityRequest(
            id=uuid.uuid7(),
            organization_id=org_id,
            code=f"SOL-{year}-{counters[year]:05d}",
            kind=kind,
            topic=topic,
            subject=subject,
            description=description,
            address=town.spot_in(sectors[sector_index].name, rng).address,
            sector_id=sectors[sector_index].id,
            community_organization_id=organizations[sector_index * 2 + rng.randrange(2)].id
            if rng.random() < 0.6
            else None,
            status=status,
            created_at=moment,
            updated_at=moment,
        )
        db.add(request)
        requests.append(request)
        steps: list[tuple[str, datetime, str | None, dict[str, str]]] = [
            ("created", moment, None, {})
        ]
        if status != RequestStatus.RECEIVED:
            referred = moment + (now - moment) * rng.uniform(0.02, 0.12)
            request.department_id = departments[department].id
            details = {
                "from": "received",
                "to": "referred",
                "department": DEPARTMENTS[department],
            }
            steps.append(("status_changed", referred, None, details))
            started = referred + (now - referred) * rng.uniform(0.05, 0.2)
            if status in (RequestStatus.IN_PROGRESS, RequestStatus.RESOLVED):
                details = {"from": "referred", "to": "in_progress"}
                steps.append(("status_changed", started, None, details))
            if status in (RequestStatus.RESOLVED, RequestStatus.REJECTED):
                closed = min(started + timedelta(days=rng.uniform(1, 12)), now)
                request.closed_at = closed
                request.resolution = (
                    rng.choice(RESOLUTIONS)
                    if status == RequestStatus.RESOLVED
                    else "No corresponde a una competencia municipal. Se informó a quién acudir."
                )
                details = {"to": status.value}
                steps.append(("status_changed", closed, request.resolution, details))
                if status == RequestStatus.RESOLVED and rng.random() < 0.55:
                    request.satisfaction = rng.choices((2, 3, 4, 5), weights=(1, 2, 5, 5))[0]
        request.updated_at = steps[-1][1]
        db.add_all(
            CommunityRequestEvent(
                organization_id=org_id,
                request_id=request.id,
                actor_name=OFFICER,
                kind=event,
                message=message,
                details=details,
                created_at=at,
            )
            for event, at, message, details in steps
        )
    db.add_all(
        RequestCounter(organization_id=org_id, year=year, last=last)
        for year, last in counters.items()
    )

    meetings = []
    for index, (offset, hour, meeting_kind, title, attendance, minutes) in enumerate(MEETINGS):
        sector = sectors[index % len(sectors)]
        meetings.append(
            Meeting(
                id=uuid.uuid7(),
                organization_id=org_id,
                kind=meeting_kind,
                title=title,
                starts_at=day(offset, hour),
                place=f"Sede vecinal {NEIGHBORHOODS[index % len(sectors)]}"
                if meeting_kind == MeetingKind.MEETING
                else f"Plaza en {sector.name}",
                sector_id=sector.id,
                community_organization_id=organizations[(index % len(sectors)) * 2].id,
                attendance=attendance,
                minutes=minutes,
            )
        )
    db.add_all(meetings)
    await db.flush()
    for due, department, text, source, met in COMMITMENTS:
        db.add(
            Commitment(
                organization_id=org_id,
                description=text,
                due_on=day(due, 12).date(),
                department_id=departments[department].id,
                meeting_id=meetings[source].id if source is not None else None,
                completed_at=day(due - 2, 12) if met else None,
                completion_note="Cumplido e informado a la comunidad." if met else None,
            )
        )
    await db.flush()
