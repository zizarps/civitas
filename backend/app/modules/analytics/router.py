from datetime import date, datetime, timedelta
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import extract, func, select

from app.core import pdf
from app.core.context import Context, require
from app.core.db import utcnow
from app.core.errors import AppError
from app.core.permissions import Permission as P
from app.modules.analytics import report
from app.modules.analytics.schemas import DayCount, HourCell, NamedCount, Summary, Totals
from app.modules.geo.models import Sector
from app.modules.identity.models import Organization
from app.modules.incidents.models import (
    OPEN_STATUSES,
    Incident,
    IncidentCategory,
    IncidentStatus,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])
CanAnalyze = Annotated[Context, Depends(require(P.ANALYTICS_READ))]


async def _totals(ctx: Context, start: datetime, end: datetime) -> Totals:
    def minutes(column: Any) -> Any:
        # The median: a single forgotten incident would distort an average.
        return func.percentile_cont(0.5).within_group(
            extract("epoch", column - Incident.reported_at) / 60
        )

    row = (
        await ctx.db.execute(
            select(
                func.count().label("reported"),
                func.count().filter(Incident.status == IncidentStatus.RESOLVED).label("resolved"),
                func.count().filter(Incident.status.in_(OPEN_STATUSES)).label("open"),
                minutes(Incident.assigned_at).label("minutes_to_assign"),
                minutes(Incident.attended_at).label("minutes_to_attend"),
                minutes(Incident.closed_at).label("minutes_to_close"),
            ).where(
                Incident.organization_id == ctx.org_id,
                Incident.reported_at >= start,
                Incident.reported_at < end,
            )
        )
    ).one()
    return Totals.model_validate(row)


@router.get("/summary")
async def summary(
    ctx: CanAnalyze, date_from: date | None = None, date_to: date | None = None
) -> Summary:
    """Both dates are inclusive, in the organization's time zone."""
    zone_name = (
        await ctx.db.scalar(select(Organization.timezone).where(Organization.id == ctx.org_id))
        or "UTC"
    )
    zone = ZoneInfo(zone_name)
    last = date_to or utcnow().astimezone(zone).date()
    first = date_from or last - timedelta(days=29)
    days = (last - first).days + 1
    if not 1 <= days <= 366:
        raise AppError("invalid_range", "El periodo debe tener entre 1 y 366 días.")

    def midnight(day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=zone)

    start, end = midnight(first), midnight(last + timedelta(days=1))
    in_period = (
        Incident.organization_id == ctx.org_id,
        Incident.reported_at >= start,
        Incident.reported_at < end,
    )
    local = func.timezone(zone_name, Incident.reported_at)
    day = func.date(local)
    counts = {
        row_day: (reported, resolved)
        for row_day, reported, resolved in await ctx.db.execute(
            select(
                day,
                func.count(),
                func.count().filter(Incident.status == IncidentStatus.RESOLVED),
            )
            .where(*in_period)
            .group_by(day)
        )
    }
    total = func.count().label("total")
    categories = await ctx.db.execute(
        select(IncidentCategory.name, total)
        .join(Incident, Incident.category_id == IncidentCategory.id)
        .where(*in_period)
        .group_by(IncidentCategory.name)
        .order_by(total.desc())
    )
    by_sector = await ctx.db.execute(
        select(func.coalesce(Sector.name, "Fuera de sectores").label("name"), total)
        .select_from(Incident)
        .outerjoin(Sector, Sector.id == Incident.sector_id)
        .where(*in_period)
        .group_by(Sector.name)
        .order_by(total.desc())
    )
    weekday, hour = extract("isodow", local), extract("hour", local)
    by_hour = await ctx.db.execute(
        select(weekday.label("weekday"), hour.label("hour"), total)
        .where(*in_period)
        .group_by(weekday, hour)
    )
    dates = [first + timedelta(days=offset) for offset in range(days)]
    return Summary(
        date_from=first,
        date_to=last,
        current=await _totals(ctx, start, end),
        previous=await _totals(ctx, midnight(first - timedelta(days=days)), start),
        by_day=[
            DayCount(
                day=item,
                reported=counts.get(item, (0, 0))[0],
                resolved=counts.get(item, (0, 0))[1],
            )
            for item in dates
        ],
        by_category=[NamedCount.model_validate(row) for row in categories],
        by_sector=[NamedCount.model_validate(row) for row in by_sector],
        by_hour=[HourCell.model_validate(row) for row in by_hour],
    )


@router.get("/report.pdf", response_class=pdf.PdfResponse)
async def summary_report(
    ctx: CanAnalyze, date_from: date | None = None, date_to: date | None = None
) -> pdf.PdfResponse:
    """The summary of the same period, ready to print."""
    data = await summary(ctx, date_from, date_to)
    head = await pdf.letterhead(ctx)
    content = await pdf.render(
        head, "Informe de incidentes", report.period(data), report.story(data)
    )
    ctx.audit(
        "analytics.exported",
        "report",
        date_from=data.date_from.isoformat(),
        date_to=data.date_to.isoformat(),
    )
    await ctx.commit()
    return pdf.download(content, f"informe-{data.date_from}-a-{data.date_to}.pdf")
