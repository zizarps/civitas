import io
from datetime import date, timedelta

import pytest
from pypdf import PdfReader

from app.core import pdf
from app.modules.analytics import report as statistics
from app.modules.analytics.schemas import DayCount
from app.modules.dispatch.models import AssignmentStatus
from app.modules.incidents import report as sheet
from app.modules.incidents.models import IncidentSource, IncidentStatus, Priority
from tests.conftest import Tenant


def read(content: bytes) -> tuple[PdfReader, str]:
    document = PdfReader(io.BytesIO(content))
    return document, " ".join(" ".join(page.extract_text() for page in document.pages).split())


async def test_the_period_report_matches_the_statistics(town: Tenant):
    for _ in range(3):
        await town.incident()
    analyst = await town.as_("analyst")
    data = (await analyst.get("/analytics/summary")).json()
    response = await analyst.get("/analytics/report.pdf")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert (
        f"informe-{data['date_from']}-a-{data['date_to']}.pdf"
        in (response.headers["content-disposition"])
    )
    document, content = read(response.content)
    assert document.metadata.title.startswith("Informe de incidentes")
    assert "Incidentes reportados 3 0 Sin base" in content
    assert "Centro 3 100 %" in content
    assert f"Página 1 de {len(document.pages)}" in content

    admin = await town.as_("municipal_admin")
    audit = (await admin.get("/audit", params={"action": "analytics."})).json()
    assert audit["items"][0]["details"] == {
        "date_from": data["date_from"],
        "date_to": data["date_to"],
    }


async def test_a_period_without_incidents_or_out_of_range(town: Tenant):
    analyst = await town.as_("analyst")
    empty = await analyst.get(
        "/analytics/report.pdf", params={"date_from": "2020-01-01", "date_to": "2020-01-01"}
    )
    assert "No se reportaron incidentes" in read(empty.content)[1]
    long = {"date_from": "2020-01-01", "date_to": "2022-01-01"}
    assert (await analyst.get("/analytics/report.pdf", params=long)).status_code == 400


async def test_an_incident_sheet_tells_the_whole_story(town: Tenant):
    # Markup must be printed as written: read as markup, it would load the file.
    markup = '<img src="file:///etc/passwd"/> & <b>fuerte'
    incident = await town.incident(description=markup, address="Uno con Dos")
    path = f"/incidents/{incident['id']}"
    operator = await town.as_("operator")
    # Longer than a page, both in lines and in length.
    for message in ("línea\n" * 600, "palabra " * 490):
        assert (await operator.post(f"{path}/notes", json={"message": message})).is_success
    assigned = await operator.post(
        f"{path}/assignments", json={"resource_id": str(town.units[0]), "notes": "Por el norte"}
    )
    assert assigned.is_success, assigned.text

    supervisor = await town.as_("supervisor")
    response = await supervisor.get(f"{path}/report.pdf")
    assert response.status_code == 200, response.text
    assert f'filename="{incident["code"]}.pdf"' in response.headers["content-disposition"]
    document, content = read(response.content)
    assert len(document.pages) > 1
    for expected in (markup, "Uno con Dos", "Por el norte", "Incidente registrado", "asignada"):
        assert expected in content
    assert content.index("Incidente registrado") < content.index("palabra")


async def test_reports_need_their_permission_and_stay_in_town(town: Tenant, other_town: Tenant):
    incident = await town.incident()
    path = f"/incidents/{incident['id']}/report.pdf"
    for role in ("operator", "agent", "auditor"):
        assert (await (await town.as_(role)).get(path)).status_code == 403
    for role in ("operator", "agent"):
        assert (await (await town.as_(role)).get("/analytics/report.pdf")).status_code == 403
    assert (await (await other_town.as_("supervisor")).get(path)).status_code == 404


def test_every_value_has_a_name():
    assert set(sheet.PRIORITIES) == set(Priority)
    assert set(sheet.STATUSES) == set(IncidentStatus)
    assert set(sheet.SOURCES) == set(IncidentSource)
    assert set(sheet.ASSIGNMENTS) == set(AssignmentStatus)


@pytest.mark.parametrize(
    ("value", "shown"),
    [(None, "Sin datos"), (4.25, "4,2 min"), (59.99, "60 min"), (119.8, "2 h 0 min")],
)
def test_minutes(value: float | None, shown: str):
    assert pdf.minutes(value) == shown


def test_numbers_and_changes():
    assert [pdf.number(value) for value in (0, 1234, 1234.5)] == ["0", "1.234", "1.234,5"]
    changes = [(3, 2), (2, 3), (2, 2), (2, 0), (None, 2)]
    assert [statistics.change(*pair) for pair in changes] == [
        "50 % más",
        "33 % menos",
        "Igual",
        "Sin base",
        "Sin base",
    ]


@pytest.mark.parametrize("days", [1, 2, 366])
def test_the_daily_chart_fits_any_period(days: int):
    first = date(2026, 1, 1)
    rows = [
        DayCount(day=first + timedelta(days=index), reported=index, resolved=index // 2)
        for index in range(days)
    ]
    left, bottom, right, top = statistics._days(rows).getBounds()
    assert left >= 0 and bottom >= 0 and right <= pdf.WIDTH and top <= 175
