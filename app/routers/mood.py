from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Mood
from app.schemas import MoodOut

router = APIRouter(tags=["Mood"])


@router.get("/mood", response_model=list[MoodOut])
def daftar_mood(db: Session = Depends(get_db)):
    """Semua kategori mood (dipakai untuk pilihan catat mood dan warna grafik)."""
    return list(db.scalars(select(Mood).order_by(Mood.id)))