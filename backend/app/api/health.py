"""Health-check API routes for container orchestration and frontend diagnostics."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db


router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
    """Verify that the API process and database connection are alive."""

    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
