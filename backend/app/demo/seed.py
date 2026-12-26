"""Creates the fictional organizations. Rerunning replaces them and nothing else."""

import math
import random
import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.maintenance import owner_session
from app.core.security import hash_password, new_token
from app.demo.accounts import DEMO_ACCOUNTS, DEMO_PASSWORD
from app.demo.data import (
    CATEGORIES,
    CLOSING_REASONS,
    DESCRIPTIONS,
    POINTS_OF_INTEREST,
    STAFF,
    STREETS,
    TOWNS,
    DemoTown,
)
from app.modules.dispatch.models import Assignment, AssignmentStatus
from app.modules.geo.models import PointOfInterest, Sector
from app.modules.identity.models import Organization, Role, User
from app.modules.incidents.models import (
    Incident,
    IncidentCategory,
    IncidentCounter,
    IncidentEvent,
    IncidentSource,
    IncidentStatus,
    Priority,
)
from app.modules.resources.models import (
    LogKind,
    Resource,
    ResourceKind,
    ResourceLog,
    ResourceStatus,
)
from app.modules.shifts.models import Shift, StaffMember

HISTORY_DAYS = 180
WIDTH, HEIGHT = 0.066, 0.044  # Degrees covered by the sectors.
AGENT_UNIT_INDEX = 0  # This unit is left to whoever signs in as the demo agent.
SIMULATOR_NAME = "Simulación CIVITAS"

type LngLat = tuple[float, float]
Status = IncidentStatus


def simulator_email(slug: str) -> str:
    return f"simulador.{slug}@demo.civitas.example"


def _point(position: LngLat) -> Any:
    return func.ST_SetSRID(func.ST_MakePoint(*position), 4326)


def sector_polygons(town: DemoTown, rng: random.Random) -> list[list[LngLat]]:
    """Six irregular neighbours that share their borders exactly."""

    def jitter(scale: float) -> float:
        return rng.uniform(-scale, scale)

    corners = {
        (col, row): (
            town.lng + (col / 3 - 0.5) * WIDTH + jitter(0.0035),
            town.lat + (row / 2 - 0.5) * HEIGHT + jitter(0.003),
        )
        for col in range(4)
        for row in range(3)
    }
    edges: dict[frozenset[tuple[int, int]], tuple[tuple[int, int], list[LngLat]]] = {}

    def edge(start: tuple[int, int], end: tuple[int, int]) -> list[LngLat]:
        key = frozenset((start, end))
        if key not in edges:
            (x1, y1), (x2, y2) = corners[start], corners[end]
            edges[key] = (
                start,
                [
                    (x1 + (x2 - x1) * t + jitter(0.0012), y1 + (y2 - y1) * t + jitter(0.0010))
                    for t in (0.28, 0.52, 0.76)
                ],
            )
        origin, middle = edges[key]
        return [corners[start], *(middle if origin == start else reversed(middle))]

    polygons = []
    for row in (1, 0):  # North first, so codes read like a page.
        for col in range(3):
            loop = [(col, row), (col + 1, row), (col + 1, row + 1), (col, row + 1)]
            ring = [
                point
                for index, start in enumerate(loop)
                for point in edge(start, loop[(index + 1) % 4])
            ]
            polygons.append([*ring, ring[0]])
    return polygons


def _wkt(ring: list[LngLat]) -> str:
    return "SRID=4326;MULTIPOLYGON(((" + ",".join(f"{x:.6f} {y:.6f}" for x, y in ring) + ")))"


def random_position(town: DemoTown, rng: random.Random) -> LngLat:
    """Mostly around a few recurring spots, as real demand is."""
    if rng.random() < 0.68:
        spots = random.Random(town.slug)
        centers = [
            (
                town.lng + spots.uniform(-0.36, 0.36) * WIDTH,
                town.lat + spots.uniform(-0.36, 0.36) * HEIGHT,
            )
            for _ in range(5)
        ]
        x, y = rng.choices(centers, weights=(5, 4, 3, 2, 2))[0]
        return rng.gauss(x, 0.0034), rng.gauss(y, 0.0026)
    return (
        town.lng + rng.uniform(-0.46, 0.46) * WIDTH,
        town.lat + rng.uniform(-0.45, 0.45) * HEIGHT,
    )


def random_address(rng: random.Random) -> str:
    return f"{rng.choice(STREETS)} {rng.randrange(100, 3900)}"


async def seed_demo() -> None:
    async with owner_session() as db:
        await db.execute(delete(Organization).where(Organization.is_demo))
        roles = {role.key: role for role in await db.scalars(select(Role))}
        for index, town in enumerate(TOWNS):
            await _Seeder(db, town, roles, main=index == 0).run()
        await db.commit()


class _Seeder:
    def __init__(
        self, db: AsyncSession, town: DemoTown, roles: dict[str, Role], *, main: bool
    ) -> None:
        self.db, self.town, self.roles, self.main = db, town, roles, main
        self.rng = random.Random(f"civitas:{town.slug}")
        self.now = utcnow()
        self.zone = ZoneInfo("America/Santiago")
        self.org_id = uuid.uuid7()

    async def run(self) -> None:
        self.db.add(
            Organization(
                id=self.org_id,
                name=self.town.name,
                slug=self.town.slug,
                center_lng=self.town.lng,
                center_lat=self.town.lat,
                zoom=13.2,
                is_demo=True,
            )
        )
        await self.db.flush()
        users = await self._users()
        sectors = [
            Sector(organization_id=self.org_id, name=name, code=f"S{number}", geom=_wkt(polygon))
            for number, (name, polygon) in enumerate(
                zip(self.town.sectors, sector_polygons(self.town, self.rng), strict=True), 1
            )
        ]
        self.db.add_all(sectors)
        for name, kind in POINTS_OF_INTEREST:
            self.db.add(
                PointOfInterest(
                    organization_id=self.org_id,
                    name=name,
                    kind=kind,
                    address=random_address(self.rng),
                    location=_point(random_position(self.town, self.rng)),
                )
            )
        await self.db.flush()
        resources = await self._resources(sectors)
        await self._staff_and_shifts(resources, sectors, users.get("agent"))
        categories = await self._categories()
        await self._incidents(categories, resources)

    async def _users(self) -> dict[str, User]:
        users: dict[str, User] = {}
        if self.main:
            password = hash_password(DEMO_PASSWORD)
            for account in DEMO_ACCOUNTS:
                users[account.role] = User(
                    organization_id=self.org_id,
                    role=self.roles[account.role],
                    email=account.email,
                    full_name=account.full_name,
                    password_hash=password,
                )
        # Acts as the crews in the field. It cannot sign in.
        users["simulator"] = User(
            organization_id=self.org_id,
            role=self.roles["operator"],
            email=simulator_email(self.town.slug),
            full_name=SIMULATOR_NAME,
            password_hash=hash_password(new_token()),
            is_active=False,
        )
        self.db.add_all(users.values())
        await self.db.flush()
        return users

    async def _resources(self, sectors: list[Sector]) -> list[Resource]:
        rng = self.rng
        resources: list[Resource] = []
        for index in range(self.town.units):
            kind, prefix, label = (
                (ResourceKind.VEHICLE, "M", "Móvil")
                if index % 5 < 3
                else (ResourceKind.MOTORCYCLE, "MT", "Moto")
                if index % 5 == 3
                else (ResourceKind.FOOT_TEAM, "P", "Patrulla a pie")
            )
            number = len([item for item in resources if item.kind == kind]) + 1
            resources.append(
                Resource(
                    organization_id=self.org_id,
                    code=f"{prefix}-{number:02d}",
                    name=f"{label} {number}",
                    kind=kind,
                    plate=None if kind == ResourceKind.FOOT_TEAM else f"DEMO{index + 1:02d}",
                    status=ResourceStatus.MAINTENANCE
                    if index == self.town.units - 2
                    else ResourceStatus.AVAILABLE,
                    sector_id=sectors[index % len(sectors)].id,
                    odometer_km=0
                    if kind == ResourceKind.FOOT_TEAM
                    else rng.randrange(8_000, 96_000),
                    location=_point(random_position(self.town, rng)),
                    located_at=self.now,
                )
            )
        self.db.add_all(resources)
        await self.db.flush()
        for resource in resources:
            if resource.kind == ResourceKind.FOOT_TEAM:
                continue
            self.db.add(
                ResourceLog(
                    organization_id=self.org_id,
                    resource_id=resource.id,
                    actor_name="Rodrigo Yáñez",
                    kind=LogKind.MAINTENANCE,
                    message="Mantención preventiva: aceite, frenos y neumáticos revisados.",
                    odometer_km=resource.odometer_km - rng.randrange(300, 4000),
                    created_at=self.now - timedelta(days=rng.randrange(5, 60)),
                )
            )
        return resources

    async def _staff_and_shifts(
        self, resources: list[Resource], sectors: list[Sector], agent: User | None
    ) -> None:
        people = STAFF if self.main else STAFF[:9]
        staff = [
            StaffMember(
                organization_id=self.org_id,
                badge=f"F-{number:03d}",
                full_name=name,
                position=position,
            )
            for number, (name, position) in enumerate(people, 101)
        ]
        self.db.add_all(staff)
        await self.db.flush()
        usable = [
            resource
            for index, resource in enumerate(resources)
            if index != AGENT_UNIT_INDEX and resource.status != ResourceStatus.MAINTENANCE
        ]
        today = self.now.astimezone(self.zone).date()
        for offset in range(-14, 15):
            day = today + timedelta(days=offset)
            for index, person in enumerate(staff):
                turn = (index + (offset + 14) // 4) % 4
                if turn == 3 or (index + offset) % 7 == 0:
                    continue  # Day off.
                start = datetime(day.year, day.month, day.day, 7 + 8 * turn, tzinfo=self.zone)
                resource = usable[(index // 4 + turn) % len(usable)]
                self.db.add(
                    Shift(
                        organization_id=self.org_id,
                        staff_id=person.id,
                        resource_id=resource.id,
                        sector_id=sectors[index % len(sectors)].id,
                        starts_at=start,
                        ends_at=(start + timedelta(hours=8)),
                    )
                )
        if agent is not None:
            member = StaffMember(
                organization_id=self.org_id,
                user_id=agent.id,
                badge="F-100",
                full_name=agent.full_name,
                position="Patrullero",
            )
            self.db.add(member)
            await self.db.flush()
            start = self.now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
            self.db.add(
                Shift(
                    organization_id=self.org_id,
                    staff_id=member.id,
                    resource_id=resources[AGENT_UNIT_INDEX].id,
                    starts_at=start,
                    ends_at=start + timedelta(hours=12),
                )
            )
        await self.db.flush()

    async def _categories(self) -> dict[str, tuple[IncidentCategory, list[IncidentCategory]]]:
        result = {}
        for name, priority, _, children in CATEGORIES:
            parent = IncidentCategory(
                organization_id=self.org_id, name=name, default_priority=priority
            )
            self.db.add(parent)
            await self.db.flush()
            subcategories = [
                IncidentCategory(
                    organization_id=self.org_id,
                    parent_id=parent.id,
                    name=child,
                    default_priority=priority,
                )
                for child in children
            ]
            self.db.add_all(subcategories)
            result[name] = (parent, subcategories)
        await self.db.flush()
        return result

    def _report_times(self) -> list[datetime]:
        """More demand in the evening and at weekends."""
        rng, times = self.rng, []
        today = self.now.astimezone(self.zone).date()
        hours = [2 + 3 * math.exp(-(((hour - 20) % 24 - 2) ** 2) / 18) for hour in range(24)]
        for offset in range(HISTORY_DAYS, -1, -1):
            day = today - timedelta(days=offset)
            expected = self.town.history_per_day * (1.4 if day.weekday() >= 4 else 0.9)
            for _ in range(max(0, round(rng.gauss(expected, 1.8)))):
                hour = rng.choices(range(24), weights=hours)[0]
                moment = datetime(
                    day.year, day.month, day.day, hour, rng.randrange(60), tzinfo=self.zone
                )
                if moment < self.now - timedelta(hours=3):
                    times.append(moment)
        return sorted(times)

    async def _incidents(
        self,
        categories: dict[str, tuple[IncidentCategory, list[IncidentCategory]]],
        resources: list[Resource],
    ) -> None:
        rng = self.rng
        counters: dict[int, int] = {}
        operator = "Marcela Riquelme Demo" if self.main else SIMULATOR_NAME

        def build(name: str, moment: datetime, status: Status) -> Incident:
            category, children = categories[name]
            year = moment.astimezone(self.zone).year
            counters[year] = counters.get(year, 0) + 1
            choice = rng.randrange(3)
            incident = Incident(
                id=uuid.uuid7(),
                organization_id=self.org_id,
                code=f"INC-{year}-{counters[year]:06d}",
                category_id=category.id,
                subcategory_id=children[choice].id,
                priority=category.default_priority
                if rng.random() < 0.8
                else rng.choice(list(Priority)[1:]),
                status=status,
                source=rng.choices(list(IncidentSource), weights=(6, 3, 1, 2, 1))[0],
                description=DESCRIPTIONS[name][choice],
                address=random_address(rng),
                location=_point(random_position(self.town, rng)),
                reported_at=moment,
                created_at=moment,
                updated_at=moment,
            )
            self.db.add(incident)
            self._event(incident, "created", moment, operator)
            return incident

        names = [name for name, *_ in CATEGORIES]
        weights = [weight for _, _, weight, _ in CATEGORIES]
        crews = [item for item in resources if item.status == ResourceStatus.AVAILABLE]
        for moment in self._report_times():
            name = rng.choices(names, weights=weights)[0]
            closed = rng.choices(
                (Status.RESOLVED, Status.CANCELLED, Status.ADMIN_CLOSED), weights=(86, 8, 6)
            )[0]
            incident = build(name, moment, closed)
            incident.closure_reason = rng.choice(CLOSING_REASONS)
            urgency = {"critical": 0.35, "high": 0.7}.get(incident.priority, 1.3)
            assigned = moment + timedelta(minutes=rng.lognormvariate(1.5, 0.6) * urgency)
            attended = assigned + timedelta(minutes=rng.lognormvariate(2.2, 0.5) * urgency)
            finished = attended + timedelta(minutes=rng.lognormvariate(3.2, 0.6))
            incident.closed_at = incident.updated_at = finished
            if closed == Status.RESOLVED:
                incident.assigned_at, incident.attended_at = assigned, attended
                unit = rng.choice(crews)
                self.db.add(
                    Assignment(
                        organization_id=self.org_id,
                        incident_id=incident.id,
                        resource_id=unit.id,
                        status=AssignmentStatus.COMPLETED,
                        assigned_by_name=operator,
                        created_at=assigned,
                        acknowledged_at=assigned + timedelta(minutes=1),
                        arrived_at=attended,
                        ended_at=finished,
                    )
                )
                self._event(incident, "unit_assigned", assigned, operator, resource=unit.code)
                self._event(incident, "unit_on_scene", attended, SIMULATOR_NAME, resource=unit.code)
            self._event(
                incident,
                "status_changed",
                finished,
                operator,
                message=incident.closure_reason,
                to=closed,
            )

        # What the operations center finds when it opens.
        current = [
            ("Emergencia", Status.RECEIVED, 2),
            ("Ruidos molestos", Status.RECEIVED, 4),
            ("Tránsito", Status.RECEIVED, 7),
            ("Convivencia vecinal", Status.PENDING, 12),
            ("Infraestructura pública", Status.PENDING, 48),
            ("Ruidos molestos", Status.PENDING, 21),
            ("Asistencia comunitaria", Status.ASSIGNED, 9),
            ("Tránsito", Status.ASSIGNED, 15),
            ("Emergencia", Status.IN_PROGRESS, 26),
            ("Infraestructura pública", Status.REFERRED, 130),
        ]
        if not self.main:
            current = current[2:8]
        available = list(crews)
        for name, status, minutes in sorted(current, key=lambda item: -item[2]):
            moment = self.now - timedelta(minutes=minutes)
            incident = build(name, moment, status)
            if status in (Status.ASSIGNED, Status.IN_PROGRESS) and available:
                # The demo agent's unit takes the last one, so there is something to do.
                last = name == "Asistencia comunitaria"
                unit = available.pop(0 if last else -1)
                self._attach(incident, unit, operator, on_scene=status == Status.IN_PROGRESS)

        for year, last_number in counters.items():
            self.db.add(IncidentCounter(organization_id=self.org_id, year=year, last=last_number))
        await self.db.flush()
        await self.db.execute(
            Incident.__table__.update()  # type: ignore[attr-defined]
            .where(Incident.organization_id == self.org_id)
            .values(
                sector_id=select(Sector.id)
                .where(
                    Sector.organization_id == self.org_id,
                    func.ST_Covers(Sector.geom, Incident.location),
                )
                .limit(1)
                .scalar_subquery()
            )
        )

    def _attach(self, incident: Incident, unit: Resource, by: str, *, on_scene: bool) -> None:
        assigned = incident.reported_at + timedelta(minutes=3)
        arrived = assigned + timedelta(minutes=7) if on_scene else None
        incident.assigned_at, incident.attended_at = assigned, arrived
        unit.status = ResourceStatus.ON_SCENE if on_scene else ResourceStatus.ASSIGNED
        self.db.add(
            Assignment(
                organization_id=self.org_id,
                incident_id=incident.id,
                resource_id=unit.id,
                status=AssignmentStatus.ON_SCENE if on_scene else AssignmentStatus.PENDING,
                assigned_by_name=by,
                created_at=assigned,
                acknowledged_at=arrived,
                arrived_at=arrived,
            )
        )
        self._event(incident, "unit_assigned", assigned, by, resource=unit.code)
        if arrived:
            self._event(incident, "unit_on_scene", arrived, SIMULATOR_NAME, resource=unit.code)

    def _event(
        self,
        incident: Incident,
        kind: str,
        moment: datetime,
        actor: str,
        message: str | None = None,
        **details: Any,
    ) -> None:
        self.db.add(
            IncidentEvent(
                organization_id=self.org_id,
                incident_id=incident.id,
                actor_name=actor,
                kind=kind,
                message=message,
                details=details,
                created_at=moment,
            )
        )
