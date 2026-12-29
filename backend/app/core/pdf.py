"""The look shared by every PDF: letterhead, type, tables and page numbers."""

import io
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import Response
from fastapi.concurrency import run_in_threadpool
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table

from app.core.context import Context
from app.core.db import utcnow
from app.modules.identity.models import Organization

# The light theme of the interface.
INK, MUTED, ACCENT = HexColor("#17232b"), HexColor("#4a5b64"), HexColor("#17657a")
LINE, RAISED, PAPER = HexColor("#d2dbdf"), HexColor("#f3f6f7"), HexColor("#ffffff")
SERIES = HexColor("#0080a8"), HexColor("#d9702b")

REGULAR, SEMIBOLD = "Civitas", "Civitas-Semibold"
_FONTS = Path(__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont(REGULAR, _FONTS / "regular.ttf"))
pdfmetrics.registerFont(TTFont(SEMIBOLD, _FONTS / "semibold.ttf"))
# Registered fonts keep state while a document is written.
_writing = threading.Lock()

MARGIN = 18 * mm
_PADDING = 6  # ReportLab adds it around the text of every page.
WIDTH = A4[0] - 2 * MARGIN

BODY = ParagraphStyle("body", fontName=REGULAR, fontSize=9.5, leading=13.5, textColor=INK)
STRONG = ParagraphStyle("strong", BODY, fontName=SEMIBOLD)
NOTE = ParagraphStyle("note", BODY, fontSize=8.5, leading=12, textColor=MUTED)
RIGHT = ParagraphStyle("right", BODY, alignment=2)
RIGHT_STRONG = ParagraphStyle("right-strong", STRONG, alignment=2)
CAPTION = ParagraphStyle("caption", NOTE, spaceBefore=5)
RIGHT_NOTE = ParagraphStyle("right-note", NOTE, alignment=2)
HEADING = ParagraphStyle(
    "heading", STRONG, fontSize=12, leading=16, spaceBefore=16, spaceAfter=5, keepWithNext=1
)
SUBTITLE = ParagraphStyle("subtitle", BODY, fontSize=11, leading=15, textColor=MUTED)
TITLE = ParagraphStyle("title", STRONG, fontSize=19, leading=24)

MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


class PdfResponse(Response):
    media_type = "application/pdf"


def download(content: bytes, filename: str) -> PdfResponse:
    return PdfResponse(
        content, headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@dataclass(frozen=True)
class Letterhead:
    organization: str
    is_demo: bool
    author: str
    zone: ZoneInfo
    issued_at: datetime

    def time(self, at: datetime) -> str:
        local = at.astimezone(self.zone)
        return f"{short_day(local.date())}, {local:%H:%M}"

    def moment(self, at: datetime) -> str:
        local = at.astimezone(self.zone)
        return f"{short_day(local.date())} {local.year}, {local:%H:%M}"


async def letterhead(ctx: Context) -> Letterhead:
    organization = await ctx.db.get_one(Organization, ctx.org_id)
    return Letterhead(
        organization=organization.name,
        is_demo=organization.is_demo,
        author=ctx.user.full_name,
        zone=ZoneInfo(organization.timezone),
        issued_at=utcnow(),
    )


def short_day(day: date) -> str:
    return f"{day.day} {MONTHS[day.month - 1][:3]}"


def long_day(day: date) -> str:
    return f"{day.day} de {MONTHS[day.month - 1]} de {day.year}"


def number(value: float) -> str:
    """At most one decimal, written as in Chile: 1.234,5."""
    text = f"{value:,.1f}".removesuffix(".0")
    return text.translate(str.maketrans(",.", ".,"))


def minutes(value: float | None) -> str:
    if value is None:
        return "Sin datos"
    if value < 60:
        return f"{number(value)} min"
    hours, rest = divmod(round(value), 60)
    return f"{number(hours)} h {rest} min"


def text(value: object, style: ParagraphStyle = BODY) -> Paragraph:
    """Plain text. Paragraphs read markup, which could load files, so it is always escaped."""
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def grid(
    rows: Sequence[list[Any]],
    widths: Sequence[float],
    *,
    header: bool = True,
    style: Sequence[tuple[Any, ...]] = (),
) -> Table:
    return Table(
        rows,
        colWidths=widths,
        repeatRows=1 if header else 0,
        hAlign="LEFT",
        style=[
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (0, -1), 0),
            ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
            *style,
        ],
    )


def blend(color: Color, strength: float) -> Color:
    """The colour over white paper, without transparency, which some printers handle badly."""
    return Color(*(1 - (1 - part) * strength for part in (color.red, color.green, color.blue)))


class _NumberedCanvas(Canvas):
    """Holds the pages back until their total is known."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._pages: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._pages.append(dict(self.__dict__))
        self._startPage()  # type: ignore[attr-defined]

    def save(self) -> None:
        for page in self._pages:
            self.__dict__.update(page)
            self.setFont(REGULAR, 8)
            self.setFillColor(MUTED)
            self.drawRightString(
                A4[0] - MARGIN, 11 * mm, f"Página {self.getPageNumber()} de {len(self._pages)}"
            )
            super().showPage()
        super().save()


def _write(head: Letterhead, title: str, subtitle: str, story: list[Flowable]) -> bytes:
    def frame(canvas: Canvas, first: bool) -> None:
        canvas.saveState()
        canvas.setFont(REGULAR, 8)
        canvas.setFillColor(MUTED)
        source = f"Generado en CIVITAS el {head.moment(head.issued_at)} por {head.author}"
        if head.is_demo:
            source = f"Datos ficticios. {source}"
        canvas.drawString(MARGIN, 11 * mm, source)
        if not first:
            canvas.drawString(MARGIN, A4[1] - 12 * mm, title)
            canvas.drawRightString(A4[0] - MARGIN, A4[1] - 12 * mm, head.organization)
        canvas.restoreState()

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN - _PADDING,
        rightMargin=MARGIN - _PADDING,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=f"{title}, {head.organization}",
        author=head.author,
        creator="CIVITAS",
        lang="es-CL",
    )
    opening = [
        text(head.organization, NOTE),
        text(title, TITLE),
        text(subtitle, SUBTITLE),
        Spacer(0, 10),
    ]
    with _writing:
        document.build(
            [*opening, *story],
            onFirstPage=lambda canvas, _: frame(canvas, True),
            onLaterPages=lambda canvas, _: frame(canvas, False),
            canvasmaker=_NumberedCanvas,
        )
    return buffer.getvalue()


async def render(head: Letterhead, title: str, subtitle: str, story: list[Flowable]) -> bytes:
    return await run_in_threadpool(_write, head, title, subtitle, story)
