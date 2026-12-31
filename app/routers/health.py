from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import ApiError

router = APIRouter(tags=["Operations"])


@router.get("/livez", summary="The API is running")
async def alive() -> dict:
    return {"status": "ok"}


@router.get("/readyz", summary="The API can receive requests")
@router.get("/health", summary="Checks the API and the database connection")
def health(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise ApiError(503, "DATABASE_UNAVAILABLE", "The database is unavailable") from exc
    return {"status": "ok"}
