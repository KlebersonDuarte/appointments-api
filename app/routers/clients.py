from math import ceil
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import ApiError
from app.models import Client
from app.schemas import ClientIn, ClientOut, Page
from app.security import ApiKeyRequired

router = APIRouter(prefix="/clients", tags=["Clients"], dependencies=[ApiKeyRequired])


@router.post("", response_model=ClientOut, status_code=201, summary="Create a client")
def create_client(data: ClientIn, db: Session = Depends(get_db)):
    email = data.email.lower()

    if db.scalar(select(Client).where(Client.email == email)):
        raise ApiError(409, "EMAIL_ALREADY_REGISTERED", "A client with this email already exists")

    client = Client(name=data.name, email=email, phone=data.phone)
    db.add(client)
    try:
        db.commit()
    except IntegrityError as exc:  # two identical requests at the same time
        db.rollback()
        raise ApiError(409, "EMAIL_ALREADY_REGISTERED", "A client with this email already exists") from exc
    return client


@router.get("", response_model=Page[ClientOut], summary="List clients")
def list_clients(
    db: Session = Depends(get_db),
    search: Annotated[str | None, Query(description="Part of the name or email")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    query = select(Client)
    if search:
        pattern = f"%{search}%"
        query = query.where(Client.name.ilike(pattern) | Client.email.ilike(pattern))

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(query.order_by(Client.name).offset((page - 1) * limit).limit(limit)).all()
    return Page(items=items, page=page, limit=limit, total=total, pages=ceil(total / limit))


@router.get("/{client_id}", response_model=ClientOut, summary="Get a client")
def get_client(client_id: int, db: Session = Depends(get_db)):
    client = db.get(Client, client_id)
    if client is None:
        raise ApiError(404, "CLIENT_NOT_FOUND", f"Client {client_id} not found")
    return client
