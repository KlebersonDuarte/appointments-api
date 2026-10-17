"""Business rules of the scheduling: working hours, slots and conflicts.

Kept apart from the routers so the rules can be read (and tested) on their own.
"""

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import Appointment, AppointmentStatus, Professional


def slot_length(professional: Professional) -> timedelta:
    return timedelta(minutes=professional.slot_minutes)


def generate_slots(professional: Professional, day: date) -> list[tuple[datetime, datetime]]:
    """Every slot of a day, from the opening time, one after the other, while it still fits."""
    if day.weekday() not in professional.work_days_list:
        return []

    cursor = datetime.combine(day, professional.work_start)
    closing = datetime.combine(day, professional.work_end)
    step = slot_length(professional)

    slots = []
    while cursor + step <= closing:
        slots.append((cursor, cursor + step))
        cursor += step
    return slots


def scheduled_in_range(db: Session, column, start: datetime, end: datetime, value: int) -> list[Appointment]:
    """Scheduled appointments of someone that overlap [start, end).

    Two periods overlap when each one starts before the other one ends.
    """
    return list(
        db.scalars(
            select(Appointment).where(
                column == value,
                Appointment.status == AppointmentStatus.SCHEDULED,
                Appointment.start < end,
                Appointment.end > start,
            )
        )
    )


def free_slots(db: Session, professional: Professional, day: date, now: datetime) -> list[tuple[datetime, datetime]]:
    slots = generate_slots(professional, day)
    if not slots:
        return []

    booked = scheduled_in_range(db, Appointment.professional_id, slots[0][0], slots[-1][1], professional.id)
    return [
        (start, end) for start, end in slots if start > now and not any(a.start < end and a.end > start for a in booked)
    ]


def validate_booking_time(professional: Professional, start: datetime, now: datetime) -> datetime:
    """Checks that `start` is a valid, future slot of the professional. Returns the end time."""
    end = start + slot_length(professional)

    if start <= now:
        raise ApiError(422, "PAST_DATETIME", "The appointment must be in the future")

    opening = datetime.combine(start.date(), professional.work_start)
    closing = datetime.combine(start.date(), professional.work_end)
    if start.weekday() not in professional.work_days_list or start < opening or end > closing:
        raise ApiError(
            422,
            "OUTSIDE_WORKING_HOURS",
            f"{professional.name} does not work at this time "
            f"({professional.work_start:%H:%M}-{professional.work_end:%H:%M}, "
            f"days {professional.work_days_list})",
        )

    minutes_since_opening = (start - opening).total_seconds() / 60
    if minutes_since_opening % professional.slot_minutes != 0 or start.second or start.microsecond:
        raise ApiError(
            422,
            "INVALID_SLOT",
            f"Appointments start at {professional.slot_minutes}-minute marks counted from "
            f"{professional.work_start:%H:%M}",
        )

    return end
