from datetime import date, datetime, time
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.models import AppointmentStatus

Name = Annotated[str, Field(min_length=2, max_length=100)]


# ---------- Professionals ----------
class ProfessionalIn(BaseModel):
    name: Name
    specialty: Annotated[str, Field(max_length=100)] | None = None
    work_days: list[Annotated[int, Field(ge=0, le=6)]] = Field(
        default=[0, 1, 2, 3, 4], description="0 = Monday ... 6 = Sunday"
    )
    work_start: time = time(9, 0)
    work_end: time = time(17, 0)
    slot_minutes: Annotated[int, Field(ge=5, le=240)] = 30

    @field_validator("work_days")
    @classmethod
    def days_are_unique_and_not_empty(cls, days: list[int]) -> list[int]:
        if not days:
            raise ValueError("must have at least one day")
        if len(set(days)) != len(days):
            raise ValueError("must not repeat days")
        return sorted(days)

    @model_validator(mode="after")
    def hours_fit_a_slot(self) -> "ProfessionalIn":
        minutes = (self.work_end.hour * 60 + self.work_end.minute) - (
            self.work_start.hour * 60 + self.work_start.minute
        )
        if minutes < self.slot_minutes:
            raise ValueError("work_end must be after work_start by at least one slot")
        return self


class ProfessionalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    specialty: str | None
    work_days: list[int] = Field(validation_alias="work_days_list")
    work_start: time
    work_end: time
    slot_minutes: int


# ---------- Clients ----------
class ClientIn(BaseModel):
    name: Name
    email: EmailStr
    phone: Annotated[str, Field(max_length=30)] | None = None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    phone: str | None


# ---------- Appointments ----------
class AppointmentIn(BaseModel):
    professional_id: int
    client_id: int
    start: datetime = Field(description="Local time of the business, without time zone: 2026-10-19T09:00")
    notes: Annotated[str, Field(max_length=500)] | None = None

    @field_validator("start")
    @classmethod
    def must_be_local_time(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            raise ValueError("send the local time without a time zone, like 2026-10-19T09:00")
        return value


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    professional_id: int
    client_id: int
    start: datetime
    end: datetime
    status: AppointmentStatus
    notes: str | None
    created_at: datetime
    cancelled_at: datetime | None


# ---------- Availability ----------
class Slot(BaseModel):
    start: time
    end: time


class AvailabilityOut(BaseModel):
    professional_id: int
    date: date
    working_day: bool
    slot_minutes: int
    slots: list[Slot]


# ---------- Pagination ----------
class Page[T](BaseModel):
    items: list[T]
    page: int
    limit: int
    total: int
    pages: int
