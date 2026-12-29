"""Moves fictional units and reports their progress, through the same services as people.

It plays the crews. Assignments stay with whoever is using the demo, except when the
queue grows past QUEUE_LIMIT: then it plays a second operator so the demo never stalls.
"""

import asyncio
import logging
import random
import uuid
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import Row, select, update

from app.core.config import get_settings
from app.core.context import Context
from app.core.db import SessionFactory, bind_organization, utcnow
from app.core.errors import AppError
from app.core.events import Event, publish
from app.core.permissions import Permission
from app.core.schemas import Point
from app.demo.city import City, LngLat, city
from app.demo.data import DESCRIPTIONS, TOWNS, WEIGHTS, DemoTown
from app.demo.seed import simulator_email
from app.modules.dispatch import service as dispatch
from app.modules.dispatch.models import Assignment, AssignmentStatus
from app.modules.identity.models import User
from app.modules.incidents import service as incidents
from app.modules.incidents.defaults import STANDARD_CATEGORIES
from app.modules.incidents.models import (
    OPEN_STATUSES,
    Incident,
    IncidentCategory,
    IncidentSource,
    IncidentStatus,
)
from app.modules.incidents.schemas import IncidentCreate, StatusChange
from app.modules.resources.models import Resource, ResourceStatus
from app.modules.shifts.models import Shift, StaffMember

logger = logging.getLogger("civitas.simulator")

TICK_SECONDS = 2.0
PATROL_METRES = 14.0  # Per tick.
RESPONSE_METRES = 60.0  # Per tick. Faster than reality, to keep the demo moving.
MAX_OPEN = 18
QUEUE_LIMIT = 8

type Unit = Row[Resource, Assignment | None, Incident | None]


def advance(town: City, path: list[LngLat], metres: float) -> tuple[LngLat, list[LngLat]]:
    """Follow the path. Returns the new position and what is left of it, empty on arrival."""
    position, *left = path
    while left:
        distance = town.metres(position, left[0])
        if distance > metres:
            ratio = metres / distance
            position = (
                position[0] + (left[0][0] - position[0]) * ratio,
                position[1] + (left[0][1] - position[1]) * ratio,
            )
            return position, [position, *left]
        metres -= distance
        position = left.pop(0)
    return position, []


class Simulator:
    def __init__(self, town: DemoTown) -> None:
        self.town = town
        self.city = city(town.slug)
        self.rng = random.Random()  # Unlike the seed, movement should differ every time.
        # Per unit: the incident it drives to, or none on patrol, and the way there.
        self.paths: dict[uuid.UUID, tuple[uuid.UUID | None, list[LngLat]]] = {}
        self.next_incident = utcnow() + timedelta(seconds=25)

    async def tick(self) -> None:
        async with SessionFactory() as db:
            user = await db.scalar(
                select(User).where(User.email == simulator_email(self.town.slug))
            )
            if user is None or user.organization_id is None:
                return  # The demo is being reset.
            await bind_organization(db, user.organization_id)
            ctx = Context(db, user, frozenset(user.role.permissions), user.organization_id)
            units: Sequence[Unit] = (
                await db.execute(
                    select(Resource, Assignment, Incident)
                    .outerjoin(
                        Assignment,
                        (Assignment.resource_id == Resource.id) & Assignment.ended_at.is_(None),
                    )
                    .outerjoin(Incident, Incident.id == Assignment.incident_id)
                    .where(
                        Resource.organization_id == ctx.org_id,
                        Resource.status.in_(
                            (
                                ResourceStatus.AVAILABLE,
                                ResourceStatus.ASSIGNED,
                                ResourceStatus.ON_SCENE,
                            )
                        ),
                    )
                )
            ).all()
            by_people = set(
                await db.scalars(
                    select(Shift.resource_id)
                    .join(StaffMember, StaffMember.id == Shift.staff_id)
                    .where(StaffMember.user_id.is_not(None), Shift.ends_at > utcnow())
                )
            )
            arrived = await self._move(ctx, units)
            for _, assignment, incident in units:
                if assignment is None or incident is None:
                    continue
                if assignment.resource_id not in by_people:
                    await self._report(ctx, assignment, incident, assignment.id in arrived)
            await self._demand(ctx)

    async def _move(self, ctx: Context, units: Sequence[Unit]) -> set[uuid.UUID]:
        moved: list[dict[str, Any]] = []
        arrived: set[uuid.UUID] = set()
        for resource, assignment, incident in units:
            if resource.lng is None or resource.lat is None:
                continue
            if assignment is not None and assignment.status != AssignmentStatus.EN_ROUTE:
                continue
            purpose = incident.id if incident is not None else None
            current, path = self.paths.get(resource.id, (None, []))
            if current != purpose or not path:
                target = (
                    (incident.lng, incident.lat)
                    if incident is not None
                    else self._patrol_target(resource)
                )
                path = self.city.route((resource.lng, resource.lat), target)
            speed = PATROL_METRES * (0.35 if resource.kind == "foot_team" else 1)
            position, path = advance(
                self.city, path, RESPONSE_METRES if incident is not None else speed
            )
            self.paths[resource.id] = purpose, path
            if assignment is not None and not path:
                arrived.add(assignment.id)
            moved.append({"id": resource.id, "lng": position[0], "lat": position[1]})
        for item in moved:
            point = Point(lng=item["lng"], lat=item["lat"])
            await ctx.db.execute(
                update(Resource)
                .where(Resource.id == item["id"])
                .values(location=incidents.point_expression(point), located_at=utcnow())
                .execution_options(synchronize_session=False)
            )
        await ctx.commit()
        if moved:
            await publish(
                ctx.org_id,
                Event("resources.moved", {"units": moved}, (Permission.RESOURCES_READ,)),
            )
        return arrived

    def _patrol_target(self, resource: Resource) -> LngLat:
        """Units patrol their own sector. Those without one cover the whole town."""
        name = resource.sector.name if resource.sector else None
        if name in self.city.sectors:
            return self.city.spot_in(name, self.rng).position
        return self.city.spot(self.rng).position

    async def _report(
        self, ctx: Context, assignment: Assignment, incident: Incident, arrived: bool
    ) -> None:
        now, status = utcnow(), assignment.status
        try:
            if status == AssignmentStatus.PENDING and self.rng.random() < 0.15:
                await dispatch.advance(ctx, assignment.id, AssignmentStatus.ACKNOWLEDGED, None)
            elif status == AssignmentStatus.ACKNOWLEDGED and self.rng.random() < 0.3:
                await dispatch.advance(ctx, assignment.id, AssignmentStatus.EN_ROUTE, None)
            elif status == AssignmentStatus.EN_ROUTE and arrived:
                await dispatch.advance(ctx, assignment.id, AssignmentStatus.ON_SCENE, None)
            elif (
                status == AssignmentStatus.ON_SCENE
                and assignment.arrived_at is not None
                and now - assignment.arrived_at > timedelta(seconds=90)
                and self.rng.random() < 0.04
            ):
                await dispatch.advance(
                    ctx, assignment.id, AssignmentStatus.COMPLETED, "Atención terminada."
                )
                current = await incidents.get_incident(ctx, incident.id)
                if current.status == IncidentStatus.IN_PROGRESS:
                    await incidents.change_status(
                        ctx,
                        current.id,
                        StatusChange(
                            status=IncidentStatus.RESOLVED,
                            version=current.version,
                            reason="Situación normalizada en el lugar.",
                        ),
                    )
        except AppError as error:
            # A person acted first. Their decision stands.
            await ctx.db.rollback()
            logger.info("Skipped %s: %s", incident.code, error.code)

    async def _demand(self, ctx: Context) -> None:
        if utcnow() < self.next_incident:
            return
        self.next_incident = utcnow() + timedelta(seconds=self.rng.uniform(150, 330))
        rows = (
            await ctx.db.execute(
                select(Incident.id, Incident.status)
                .where(Incident.organization_id == ctx.org_id, Incident.status.in_(OPEN_STATUSES))
                .order_by(incidents.PRIORITY_ORDER, Incident.reported_at)
            )
        ).all()
        waiting = [
            row.id
            for row in rows
            if row.status in (IncidentStatus.RECEIVED, IncidentStatus.PENDING)
        ]
        if len(waiting) >= QUEUE_LIMIT:
            units = await dispatch.candidates(ctx, waiting[0])
            if units:
                await dispatch.assign(ctx, waiting[0], units[0][0].id, None)
        if len(rows) < MAX_OPEN:
            await self._create(ctx)

    async def _create(self, ctx: Context) -> None:
        name = self.rng.choices(list(WEIGHTS), weights=list(WEIGHTS.values()))[0]
        choice = self.rng.randrange(3)
        subcategory = next(
            children[choice] for item, _, children in STANDARD_CATEGORIES if item == name
        )
        rows = await ctx.db.execute(
            select(IncidentCategory.name, IncidentCategory.id).where(
                IncidentCategory.organization_id == ctx.org_id,
                IncidentCategory.name.in_((name, subcategory)),
            )
        )
        ids = {row.name: row.id for row in rows}
        spot = self.city.spot(self.rng)
        lng, lat = spot.position
        await incidents.create_incident(
            ctx,
            IncidentCreate(
                category_id=ids[name],
                subcategory_id=ids[subcategory],
                source=self.rng.choice(list(IncidentSource)),
                description=DESCRIPTIONS[name][choice],
                address=spot.address,
                location=Point(lng=lng, lat=lat),
            ),
        )


async def run(simulator: Simulator) -> None:
    while True:
        try:
            await simulator.tick()
        except Exception:
            # A reset can remove records mid-tick. The next tick starts clean.
            logger.exception("Tick failed for %s", simulator.town.slug)
        await asyncio.sleep(TICK_SECONDS)


async def main() -> None:
    if not get_settings().demo_mode:
        logger.info("DEMO_MODE is off. Nothing to simulate.")
        return
    async with asyncio.TaskGroup() as group:
        for town in TOWNS:
            group.create_task(run(Simulator(town)))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(main())
