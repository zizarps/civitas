"""The statistics of a period as a document."""

from typing import Any, Literal

from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect, String
from reportlab.platypus import Flowable, KeepTogether

from app.core import pdf
from app.core.pdf import text
from app.modules.analytics.schemas import DayCount, HourCell, NamedCount, Summary

type Anchor = Literal["start", "middle", "end"]

WEEKDAYS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")

INDICATORS = (
    ("Incidentes reportados", "reported", pdf.number),
    ("Resueltos", "resolved", pdf.number),
    ("Siguen abiertos", "open", pdf.number),
    ("Hasta asignar unidad", "minutes_to_assign", pdf.minutes),
    ("Hasta llegar al lugar", "minutes_to_attend", pdf.minutes),
    ("Hasta cerrar", "minutes_to_close", pdf.minutes),
)


def period(data: Summary) -> str:
    return f"Del {pdf.long_day(data.date_from)} al {pdf.long_day(data.date_to)}"


def change(current: float | None, previous: float | None) -> str:
    if current is None or not previous:
        return "Sin base"
    percent = round((current / previous - 1) * 100)
    if percent == 0:
        return "Igual"
    return f"{pdf.number(abs(percent))} % {'más' if percent > 0 else 'menos'}"


def _comparison(data: Summary) -> Flowable:
    header = [text("Indicador", pdf.NOTE)] + [
        text(name, pdf.RIGHT_NOTE) for name in ("Este periodo", "Periodo anterior", "Cambio")
    ]
    rows: list[list[Any]] = [header]
    for label, key, show in INDICATORS:
        current, previous = getattr(data.current, key), getattr(data.previous, key)
        rows.append(
            [
                text(label),
                text(show(current), pdf.RIGHT_STRONG),
                text(show(previous), pdf.RIGHT),
                text(change(current, previous), pdf.RIGHT),
            ]
        )
    return pdf.grid(rows, [pdf.WIDTH * part for part in (0.4, 0.2, 0.2, 0.2)])


def _step(top: int) -> int:
    """A round distance between about four gridlines."""
    scale = 1
    while True:
        for step in (1, 2, 5):
            if step * scale * 4 >= top:
                return step * scale
        scale *= 10


def _days(rows: list[DayCount]) -> Drawing:
    height, left, bottom = 150.0, 26.0, 16.0
    drawing = Drawing(pdf.WIDTH, height + 22)
    step = _step(max(1, *(row.reported for row in rows)))
    top = step * 4
    width = pdf.WIDTH - left - 4

    def x(index: int) -> float:
        return left + width * (index / (len(rows) - 1) if len(rows) > 1 else 0.5)

    def y(value: int) -> float:
        return bottom + (height - bottom - 6) * value / top

    def label(at: float, up: float, value: str, anchor: Anchor = "end") -> None:
        drawing.add(
            String(
                at,
                up,
                value,
                fontName=pdf.REGULAR,
                fontSize=8,
                fillColor=pdf.MUTED,
                textAnchor=anchor,
            )
        )

    for value in range(0, top + 1, step):
        drawing.add(
            Line(left, y(value), left + width, y(value), strokeColor=pdf.LINE, strokeWidth=0.5)
        )
        label(left - 6, y(value) - 3, pdf.number(value))
    marks = min(6, len(rows))
    for mark in range(marks):
        index = round(mark * (len(rows) - 1) / max(1, marks - 1))
        anchor: Anchor = "middle"
        if len(rows) > 1 and mark in (0, marks - 1):
            anchor = "end" if mark else "start"
        label(x(index), 2, pdf.short_day(rows[index].day), anchor)
    for position, (name, key) in enumerate((("Reportados", "reported"), ("Resueltos", "resolved"))):
        color = pdf.SERIES[position]
        values = [getattr(row, key) for row in rows]
        if len(rows) == 1:
            drawing.add(Rect(x(0) - 2, y(values[0]) - 2, 4, 4, fillColor=color, strokeColor=None))
        else:
            points = [part for index, value in enumerate(values) for part in (x(index), y(value))]
            drawing.add(PolyLine(points, strokeColor=color, strokeWidth=1.5, strokeLineJoin=1))
        start = left + position * 80
        drawing.add(
            Line(start, height + 13, start + 14, height + 13, strokeColor=color, strokeWidth=2)
        )
        label(start + 19, height + 10, name, "start")
    return drawing


def _ranking(rows: list[NamedCount]) -> Flowable:
    most, total = max(row.total for row in rows), sum(row.total for row in rows)
    space = pdf.WIDTH * 0.46

    def bar(value: int) -> Drawing:
        drawing = Drawing(space, 10)
        width = max(1.0, space * value / most)
        drawing.add(Rect(0, 0, width, 8, fillColor=pdf.SERIES[0], strokeColor=None))
        return drawing

    return pdf.grid(
        [
            [
                text(row.name),
                bar(row.total),
                text(pdf.number(row.total), pdf.RIGHT),
                text(f"{round(row.total / total * 100)} %", pdf.RIGHT),
            ]
            for row in rows
        ],
        [pdf.WIDTH * part for part in (0.32, 0.48, 0.1, 0.1)],
        header=False,
        style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE")],
    )


def _hours(cells: list[HourCell]) -> Flowable:
    totals = {(cell.weekday, cell.hour): cell.total for cell in cells}
    most = max(totals.values())
    name = 52.0
    style: list[tuple[Any, ...]] = [
        ("FONT", (0, 0), (-1, -1), pdf.REGULAR, 7.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), pdf.MUTED),
        ("TEXTCOLOR", (0, 1), (0, -1), pdf.MUTED),
        ("TEXTCOLOR", (1, 1), (-1, -1), pdf.INK),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, 0), (-1, -1), 1.5, pdf.PAPER),
        ("LINEAFTER", (0, 0), (-1, -1), 1.5, pdf.PAPER),
        ("BACKGROUND", (1, 1), (-1, -1), pdf.RAISED),
    ]
    rows = [["Hora", *map(str, range(24))]]
    for day, weekday in enumerate(WEEKDAYS, start=1):
        rows.append([weekday, *(str(totals.get((day, hour), "")) for hour in range(24))])
    for (day, hour), total in totals.items():
        shade = pdf.blend(pdf.SERIES[0], 0.12 + total / most * 0.48)
        style.append(("BACKGROUND", (hour + 1, day), (hour + 1, day), shade))
    return pdf.grid(rows, [name, *[(pdf.WIDTH - name) / 24] * 24], style=style)


def story(data: Summary) -> list[Flowable]:
    if data.current.reported == 0:
        return [text("No se reportaron incidentes en este periodo.")]
    return [
        KeepTogether(
            [
                text("Comparación con el periodo anterior", pdf.HEADING),
                _comparison(data),
                text(
                    "El periodo anterior tiene la misma cantidad de días. Los tiempos son "
                    "medianas: la mitad de los incidentes tardó menos.",
                    pdf.CAPTION,
                ),
            ]
        ),
        KeepTogether(
            [
                text("Incidentes por día", pdf.HEADING),
                _days(data.by_day),
                text(
                    "Resueltos cuenta, de los reportados cada día, los que ya se resolvieron.",
                    pdf.CAPTION,
                ),
            ]
        ),
        text("Por categoría", pdf.HEADING),
        _ranking(data.by_category),
        text("Por sector", pdf.HEADING),
        _ranking(data.by_sector),
        KeepTogether(
            [
                text("Carga por día y hora", pdf.HEADING),
                text("Cantidad de incidentes según la hora del reporte.", pdf.NOTE),
                _hours(data.by_hour),
            ]
        ),
    ]
