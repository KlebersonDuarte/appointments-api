from datetime import date, datetime
from math import ceil
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clock import get_now
from app.database import get_db
from app.errors import ApiError
from app.models import Appointment, AppointmentStatus, Professional
from app.schemas import AvailabilityOut, Page, ProfessionalIn, ProfessionalOut, Slot
from app.security import ApiKeyRequired
from app.services import scheduling

router = APIRouter(prefix="/professionals", tags=["Professionals"], dependencies=[ApiKeyRequired])


def get_professional_or_404(db: Session, professional_id: int) -> Professional:
    professional = db.get(Professional, professional_id)
    if professional is None:
        raise ApiError(404, "PROFESSIONAL_NOT_FOUND", f"Professional {professional_id} not found")
    return professional


@router.post("", response_model=ProfessionalOut, status_code=201, summary="Create a professional")
def create_professional(data: ProfessionalIn, db: Session = Depends(get_db)):
    professional = Professional(
        name=data.name,
        specialty=data.specialty,
        work_days=",".join(str(day) for day in data.work_days),
        work_start=data.work_start,
        work_end=data.work_end,
        slot_minutes=data.slot_minutes,
    )
    db.add(professional)
    db.commit()
    return professional


@router.get("", response_model=Page[ProfessionalOut], summary="List professionals")
def list_professionals(
    db: Session = Depends(get_db),
    search: Annotated[str | None, Query(description="Part of the name or specialty")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    query = select(Professional)
    if search:
        pattern = f"%{search}%"
        query = query.where(Professional.name.ilike(pattern) | Professional.specialty.ilike(pattern))

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(query.order_by(Professional.name).offset((page - 1) * limit).limit(limit)).all()
    return Page(items=items, page=page, limit=limit, total=total, pages=ceil(total / limit))


@router.get("/{professional_id}", response_model=ProfessionalOut, summary="Get a professional")
def get_professional(professional_id: int, db: Session = Depends(get_db)):
    return get_professional_or_404(db, professional_id)


@router.put("/{professional_id}", response_model=ProfessionalOut, summary="Replace a professional")
def update_professional(
    professional_id: int, data: ProfessionalIn, db: Session = Depends(get_db), now: datetime = Depends(get_now)
):
    professional = get_professional_or_404(db, professional_id)

    new_days = ",".join(str(day) for day in data.work_days)
    schedule_changed = (
        new_days != professional.work_days
        or data.work_start != professional.work_start
        or data.work_end != professional.work_end
        or data.slot_minutes != professional.slot_minutes
    )

    # Changing the schedule could leave booked appointments outside it, so it is only
    # allowed while nothing is scheduled in the future.
    if schedule_changed and db.scalar(
        select(func.count()).where(
            Appointment.professional_id == professional.id,
            Appointment.status == AppointmentStatus.SCHEDULED,
            Appointment.start > now,
        )
    ):
        raise ApiError(
            409,
            "HAS_FUTURE_APPOINTMENTS",
            "The schedule cannot change while there are future scheduled appointments",
        )

    professional.name = data.name
    professional.specialty = data.specialty
    professional.work_days = new_days
    professional.work_start = data.work_start
    professional.work_end = data.work_end
    professional.slot_minutes = data.slot_minutes
    db.commit()
    return professional


@router.delete("/{professional_id}", status_code=204, summary="Delete a professional")
def delete_professional(professional_id: int, db: Session = Depends(get_db)):
    professional = get_professional_or_404(db, professional_id)

    if db.scalar(select(func.count()).where(Appointment.professional_id == professional.id)):
        raise ApiError(409, "HAS_APPOINTMENTS", "A professional with appointments cannot be deleted")

    db.delete(professional)
    db.commit()
    return Response(status_code=204)


@router.get(
    "/{professional_id}/availability",
    response_model=AvailabilityOut,
    summary="Free slots of a professional on a day",
)
def availability(
    professional_id: int,
    day: Annotated[date, Query(alias="date", description="YYYY-MM-DD")],
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    professional = get_professional_or_404(db, professional_id)
    slots = scheduling.free_slots(db, professional, day, now)

    return AvailabilityOut(
        professional_id=professional.id,
        date=day,
        working_day=day.weekday() in professional.work_days_list,
        slot_minutes=professional.slot_minutes,
        slots=[Slot(start=start.time(), end=end.time()) for start, end in slots],
    )
