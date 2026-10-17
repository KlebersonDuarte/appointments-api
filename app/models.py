import enum
from datetime import datetime, time

from sqlalchemy import Enum, ForeignKey, Index, String, Text, Time, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class AppointmentStatus(enum.StrEnum):
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class Professional(Base):
    __tablename__ = "professionals"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    specialty: Mapped[str | None] = mapped_column(String(100))
    # Days of the week as numbers, Monday = 0 ... Sunday = 6, stored as "0,1,2,3,4"
    work_days: Mapped[str] = mapped_column(String(20))
    work_start: Mapped[time] = mapped_column(Time)
    work_end: Mapped[time] = mapped_column(Time)
    slot_minutes: Mapped[int]

    appointments: Mapped[list["Appointment"]] = relationship(back_populates="professional")

    @property
    def work_days_list(self) -> list[int]:
        return [int(day) for day in self.work_days.split(",") if day != ""]


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str | None] = mapped_column(String(30))

    appointments: Mapped[list["Appointment"]] = relationship(back_populates="client")


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        # Safety net against two requests booking the same slot at the same time:
        # a professional can have only ONE scheduled appointment per start time.
        # Cancelled appointments do not count, so the slot can be booked again.
        Index(
            "uq_professional_start_scheduled",
            "professional_id",
            "start",
            unique=True,
            sqlite_where=text("status = 'scheduled'"),
            postgresql_where=text("status = 'scheduled'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    professional_id: Mapped[int] = mapped_column(ForeignKey("professionals.id"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"), index=True)
    start: Mapped[datetime] = mapped_column(index=True)
    end: Mapped[datetime]
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(
            AppointmentStatus,
            native_enum=False,
            length=20,
            values_callable=lambda enum_class: [member.value for member in enum_class],
        ),
        default=AppointmentStatus.SCHEDULED,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]

    professional: Mapped[Professional] = relationship(back_populates="appointments")
    client: Mapped[Client] = relationship(back_populates="appointments")
