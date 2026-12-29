import csv
import io
import uuid
from collections.abc import Iterator
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import AwareDatetime
from sqlalchemy import func, select

from app.core import pdf
from app.core.context import Context, require
from app.core.errors import AppError
from app.core.permissions import Permission as P
from app.core.schemas import Page, Paging, paging
from app.modules.identity.models import Organization
from app.modules.incidents import attachments, report, service
from app.modules.incidents.models import (
    Incident,
    IncidentCategory,
    IncidentStatus,
    Priority,
)
from app.modules.incidents.schemas import (
    AttachmentOut,
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    IncidentCreate,
    IncidentDetail,
    IncidentListItem,
    IncidentOut,
    IncidentUpdate,
    NoteCreate,
    StatusChange,
)

router = APIRouter(tags=["incidents"])

CanRead = Annotated[Context, Depends(require(P.INCIDENTS_READ, P.INCIDENTS_READ_ASSIGNED))]
CanUpdate = Annotated[Context, Depends(require(P.INCIDENTS_UPDATE))]
# Crews can document incidents they are assigned to.
CanDocument = Annotated[Context, Depends(require(P.INCIDENTS_UPDATE, P.DISPATCH_RESPOND))]
CanExport = Annotated[Context, Depends(require(P.INCIDENTS_EXPORT))]
CanConfigure = Annotated[Context, Depends(require(P.SETTINGS_MANAGE))]

EXPORT_LIMIT = 20_000


def incident_filter(
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[list[IncidentStatus] | None, Query()] = None,
    priority: Annotated[list[Priority] | None, Query()] = None,
    category_id: uuid.UUID | None = None,
    sector_id: uuid.UUID | None = None,
    date_from: AwareDatetime | None = None,
    date_to: AwareDatetime | None = None,
    open_only: bool = False,
) -> service.IncidentFilter:
    return service.IncidentFilter(
        q=q,
        status=status or (),
        priority=priority or (),
        category_id=category_id,
        sector_id=sector_id,
        date_from=date_from,
        date_to=date_to,
        open_only=open_only,
    )


Filter = Annotated[service.IncidentFilter, Depends(incident_filter)]

_SORTS = {
    "reported_at": Incident.reported_at.asc(),
    "-reported_at": Incident.reported_at.desc(),
    "priority": service.PRIORITY_ORDER.asc(),
    "-priority": service.PRIORITY_ORDER.desc(),
    "code": Incident.code.asc(),
    "-code": Incident.code.desc(),
}


async def incident_detail(ctx: Context, incident_id: uuid.UUID) -> IncidentDetail:
    data = await service.detail(ctx, incident_id)
    incident = IncidentOut.model_validate(data.pop("incident"))
    return IncidentDetail.model_validate({**incident.model_dump(), **data}, from_attributes=True)


@router.get("/incidents")
async def list_incidents(
    ctx: CanRead,
    filters: Filter,
    page: Annotated[Paging, Depends(paging)],
    sort: Annotated[str, Query(pattern="^-?(reported_at|priority|code)$")] = "-reported_at",
) -> Page[IncidentListItem]:
    conditions = [service.visible(ctx), *filters.conditions()]
    total = await ctx.db.scalar(select(func.count()).select_from(Incident).where(*conditions))
    rows = (
        await ctx.db.scalars(
            select(Incident)
            .where(*conditions)
            .order_by(_SORTS[sort], Incident.reported_at.desc(), Incident.id)
            .limit(page.size)
            .offset(page.offset)
        )
    ).all()
    codes = await service.active_resource_codes(ctx, [row.id for row in rows])
    return Page(
        items=[
            IncidentListItem(
                **IncidentOut.model_validate(row).model_dump(),
                active_resources=codes.get(row.id, []),
            )
            for row in rows
        ],
        total=total or 0,
        page=page.page,
        size=page.size,
    )


def _csv_cell(value: object) -> str:
    """Prefix values a spreadsheet would run as a formula."""
    cell = "" if value is None else str(value)
    return f"'{cell}" if cell.startswith(("=", "+", "-", "@", "\t", "\r")) else cell


@router.get("/incidents/export.csv", response_class=StreamingResponse)
async def export_incidents(ctx: CanExport, filters: Filter) -> StreamingResponse:
    rows = (
        await ctx.db.scalars(
            select(Incident)
            .where(service.visible(ctx), *filters.conditions())
            .order_by(Incident.reported_at.desc())
            .limit(EXPORT_LIMIT + 1)
        )
    ).all()
    if len(rows) > EXPORT_LIMIT:
        raise AppError(
            "export_too_large",
            f"La exportación supera {EXPORT_LIMIT} incidentes. Acota los filtros.",
        )
    timezone = ZoneInfo(
        await ctx.db.scalar(select(Organization.timezone).where(Organization.id == ctx.org_id))
        or "UTC"
    )
    ctx.audit("incident.exported", "incident", rows=len(rows))
    await ctx.commit()

    def lines() -> Iterator[str]:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "codigo",
                "fecha",
                "categoria",
                "subcategoria",
                "prioridad",
                "estado",
                "sector",
                "direccion",
                "longitud",
                "latitud",
                "descripcion",
                "cierre",
                "motivo_cierre",
            ]
        )
        yield "\ufeff" + buffer.getvalue()  # The BOM lets Excel detect UTF-8.
        for row in rows:
            buffer.seek(0)
            buffer.truncate()
            closed = row.closed_at.astimezone(timezone) if row.closed_at else None
            texts = [
                row.code,
                row.reported_at.astimezone(timezone).isoformat(timespec="minutes"),
                row.category.name,
                row.subcategory.name if row.subcategory else None,
                row.priority,
                row.status,
                row.sector.name if row.sector else None,
                row.address,
            ]
            writer.writerow(
                [_csv_cell(value) for value in texts]
                # Numbers written by the server, not user text.
                + [f"{row.lng:.6f}", f"{row.lat:.6f}"]
                + [
                    _csv_cell(value)
                    for value in (
                        row.description,
                        closed.isoformat(timespec="minutes") if closed else None,
                        row.closure_reason,
                    )
                ]
            )
            yield buffer.getvalue()

    return StreamingResponse(
        lines(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="incidentes.csv"'},
    )


@router.post("/incidents", status_code=201)
async def create_incident(
    ctx: Annotated[Context, Depends(require(P.INCIDENTS_CREATE))], body: IncidentCreate
) -> IncidentDetail:
    incident = await service.create_incident(ctx, body)
    return await incident_detail(ctx, incident.id)


@router.get("/incidents/{incident_id}")
async def get_incident(ctx: CanRead, incident_id: uuid.UUID) -> IncidentDetail:
    return await incident_detail(ctx, incident_id)


@router.get("/incidents/{incident_id}/report.pdf", response_class=pdf.PdfResponse)
async def incident_report(ctx: CanExport, incident_id: uuid.UUID) -> pdf.PdfResponse:
    incident = await incident_detail(ctx, incident_id)
    head = await pdf.letterhead(ctx)
    content = await pdf.render(
        head,
        report.title(incident),
        f"Incidente {incident.code}",
        report.story(incident, head),
    )
    ctx.audit("incident.report_exported", "incident", incident_id, code=incident.code)
    await ctx.commit()
    return pdf.download(content, f"{incident.code}.pdf")


@router.patch("/incidents/{incident_id}")
async def update_incident(
    ctx: CanUpdate, incident_id: uuid.UUID, body: IncidentUpdate
) -> IncidentDetail:
    await service.update_incident(ctx, incident_id, body)
    return await incident_detail(ctx, incident_id)


@router.post("/incidents/{incident_id}/status")
async def change_status(
    ctx: CanUpdate, incident_id: uuid.UUID, body: StatusChange
) -> IncidentDetail:
    await service.change_status(ctx, incident_id, body)
    return await incident_detail(ctx, incident_id)


@router.post("/incidents/{incident_id}/notes", status_code=201)
async def add_note(ctx: CanDocument, incident_id: uuid.UUID, body: NoteCreate) -> IncidentDetail:
    incident = await service.get_incident(ctx, incident_id)
    service.add_event(ctx, incident, body.kind, body.message)
    service.announce(ctx, incident)
    await ctx.commit()
    return await incident_detail(ctx, incident_id)


@router.post("/incidents/{incident_id}/attachments", status_code=201)
async def upload_attachment(
    ctx: CanDocument, incident_id: uuid.UUID, file: UploadFile
) -> AttachmentOut:
    return AttachmentOut.model_validate(await attachments.store(ctx, incident_id, file))


@router.get("/incidents/{incident_id}/attachments/{attachment_id}", response_class=FileResponse)
async def download_attachment(
    ctx: CanRead, incident_id: uuid.UUID, attachment_id: uuid.UUID
) -> FileResponse:
    attachment, path = await attachments.locate(ctx, incident_id, attachment_id)
    ctx.audit("incident.attachment_read", "incident", incident_id, filename=attachment.filename)
    await ctx.commit()
    return FileResponse(path, media_type=attachment.content_type, filename=attachment.filename)


@router.get("/incident-categories")
async def list_categories(ctx: CanRead) -> list[CategoryOut]:
    rows = await ctx.db.scalars(
        select(IncidentCategory)
        .where(IncidentCategory.organization_id == ctx.org_id)
        .order_by(IncidentCategory.name)
    )
    return [CategoryOut.model_validate(row) for row in rows]


@router.post("/incident-categories", status_code=201)
async def create_category(ctx: CanConfigure, body: CategoryCreate) -> CategoryOut:
    if body.parent_id is not None:
        parent = await ctx.load(IncidentCategory, body.parent_id)
        if parent.parent_id is not None:
            raise AppError("too_deep", "Las categorías admiten un solo nivel de subcategorías.")
    category = IncidentCategory(organization_id=ctx.org_id, **body.model_dump())
    ctx.db.add(category)
    await ctx.db.flush()
    ctx.audit("category.created", "category", category.id, name=category.name)
    await ctx.commit()
    return CategoryOut.model_validate(category)


@router.patch("/incident-categories/{category_id}")
async def update_category(
    ctx: CanConfigure, category_id: uuid.UUID, body: CategoryUpdate
) -> CategoryOut:
    category = await ctx.load(IncidentCategory, category_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for name, value in changes.items():
        setattr(category, name, value)
    ctx.audit("category.updated", "category", category.id, **changes)
    await ctx.commit()
    return CategoryOut.model_validate(category)
