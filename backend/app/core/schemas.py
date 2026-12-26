from typing import Annotated

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Input(BaseModel):
    """Request bodies: unknown fields are an error, not a silent no-op."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Point(BaseModel):
    lng: Annotated[float, Field(ge=-180, le=180)]
    lat: Annotated[float, Field(ge=-90, le=90)]


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    size: int


class Paging(BaseModel):
    page: int = 1
    size: int = 25

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


def paging(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Paging:
    return Paging(page=page, size=size)


ShortText = Annotated[str, StringConstraints(min_length=1, max_length=160)]
LongText = Annotated[str, StringConstraints(min_length=1, max_length=4000)]
