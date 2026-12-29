from datetime import date

from app.core.schemas import Schema


class Totals(Schema):
    reported: int
    resolved: int
    open: int
    minutes_to_assign: float | None
    minutes_to_attend: float | None
    minutes_to_close: float | None


class DayCount(Schema):
    day: date
    reported: int
    resolved: int


class NamedCount(Schema):
    name: str
    total: int


class HourCell(Schema):
    weekday: int  # ISO: Monday is 1.
    hour: int
    total: int


class Summary(Schema):
    date_from: date
    date_to: date
    current: Totals
    previous: Totals
    by_day: list[DayCount]
    by_category: list[NamedCount]
    by_sector: list[NamedCount]
    by_hour: list[HourCell]
