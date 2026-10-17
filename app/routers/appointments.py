from datetime import date, datetime, time, timedelta
from math import ceil
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clock import get_now
from app.database import get_db
from app.errors import ApiError
from app.models import Appointment, AppointmentStatus, Client, Professional
from app.schemas import AppointmentIn, AppointmentOut, Page
from app.security import ApiKeyRequired
from app.services import scheduling

router = APIRouter(prefix="/appointments", tags=["Appointments"], dependencies=[ApiKeyRequired])


def get_appointment_or_404(db: Session, appointment_id: int) -> Appointment:
    appointment = db.get(Appointment, appointment_id)
    if appointment is None:
        raise ApiError(404, "APPOINTMENT_NOT_FOUND", f"Appointment {appointment_id} not found")
    return appointment


@router.post("", response_model=AppointmentOut, status_code=201, summary="Book an appointment")
def book_appointment(data: AppointmentIn, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    professional = db.get(Professional, data.professional_id)
    if professional is None:
        raise ApiError(404, "PROFESSIONAL_NOT_FOUND", f"Professional {data.professional_id} not found")

    client = db.get(Client, data.client_id)
    if client is None:
        raise ApiError(404, "CLIENT_NOT_FOUND", f"Client {data.client_id} not found")

    # Rules, from the cheapest to the most expensive check
    end = scheduling.validate_booking_time(professional, data.start, now)

    if scheduling.scheduled_in_range(db, Appointment.professional_id, data.start, end, professional.id):
        raise ApiError(409, "SLOT_TAKEN", "This time is already booked for the professional")

    if scheduling.scheduled_in_range(db, Appointment.client_id, data.start, end, client.id):
        raise ApiError(409, "CLIENT_BUSY", "The client already has an appointment at this time")

    appointment = Appointment(
        professional_id=professional.id,
        client_id=client.id,
        start=data.start,
        end=end,
        status=AppointmentStatus.SCHEDULED,
        notes=data.notes,
        created_at=now,
    )
    db.add(appointment)
    try:
        db.commit()
    except IntegrityError as exc:
        # Another request booked the same slot between our check and our insert.
        # The partial unique index in the database is what guarantees this never double-books.
        db.rollback()
        raise ApiError(409, "SLOT_TAKEN", "This time is already booked for the professional") from exc
    return appointment


@router.get("", response_model=Page[AppointmentOut], summary="List appointments with filters")
def list_appointments(
    db: Session = Depends(get_db),
    professional_id: int | None = None,
    client_id: int | None = None,
    status: AppointmentStatus | None = None,
    date_from: Annotated[date | None, Query(description="First day (inclusive), YYYY-MM-DD")] = None,
    date_to: Annotated[date | None, Query(description="Last day (inclusive), YYYY-MM-DD")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    if date_from and date_to and date_to < date_from:
        raise ApiError(422, "INVALID_DATE_RANGE", "date_to must not be before date_from")

    query = select(Appointment)
    if professional_id is not None:
        query = query.where(Appointment.professional_id == professional_id)
    if client_id is not None:
        query = query.where(Appointment.client_id == client_id)
    if status is not None:
        query = query.where(Appointment.status == status)
    if date_from:
        query = query.where(Appointment.start >= datetime.combine(date_from, time.min))
    if date_to:
        query = query.where(Appointment.start < datetime.combine(date_to + timedelta(days=1), time.min))

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(query.order_by(Appointment.start, Appointment.id).offset((page - 1) * limit).limit(limit)).all()
    return Page(items=items, page=page, limit=limit, total=total, pages=ceil(total / limit))


@router.get("/{appointment_id}", response_model=AppointmentOut, summary="Get an appointment")
def get_appointment(appointment_id: int, db: Session = Depends(get_db)):
    return get_appointment_or_404(db, appointment_id)


@router.post("/{appointment_id}/cancel", response_model=AppointmentOut, summary="Cancel an appointment")
def cancel_appointment(appointment_id: int, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    appointment = get_appointment_or_404(db, appointment_id)

    if appointment.status != AppointmentStatus.SCHEDULED:
        raise ApiError(
            409,
            "INVALID_STATUS",
            f"Only scheduled appointments can be cancelled (this one is {appointment.status.value})",
        )
    if appointment.start <= now:
        raise ApiError(422, "CANNOT_CANCEL_PAST", "An appointment that already started cannot be cancelled")

    appointment.status = AppointmentStatus.CANCELLED
    appointment.cancelled_at = now
    db.commit()
    return appointment


@router.post("/{appointment_id}/complete", response_model=AppointmentOut, summary="Mark an appointment as completed")
def complete_appointment(appointment_id: int, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    appointment = get_appointment_or_404(db, appointment_id)

    if appointment.status != AppointmentStatus.SCHEDULED:
        raise ApiError(
            409,
            "INVALID_STATUS",
            f"Only scheduled appointments can be completed (this one is {appointment.status.value})",
        )
    if appointment.start > now:
        raise ApiError(422, "NOT_STARTED_YET", "An appointment can only be completed after it starts")

    appointment.status = AppointmentStatus.COMPLETED
    db.commit()
    return appointment
