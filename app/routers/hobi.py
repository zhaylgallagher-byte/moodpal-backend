from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Hobi, Pengguna
from app.schemas import HobiOut, HobiSayaIn

router = APIRouter(tags=["Hobi"])


@router.get("/hobi", response_model=list[HobiOut])
def daftar_hobi(db: Session = Depends(get_db)):
    """Semua pilihan hobi (dipakai di layar daftar dan profil hobi)."""
    return list(db.scalars(select(Hobi).order_by(Hobi.id)))


@router.get("/hobi/saya", response_model=list[HobiOut])
def hobi_saya(user: Pengguna = Depends(get_current_user)):
    return sorted(user.hobi, key=lambda h: h.id)


@router.put("/hobi/saya", response_model=list[HobiOut])
def ubah_hobi_saya(
    data: HobiSayaIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Ganti seluruh pilihan hobi pengguna (UC002). Minimal satu hobi."""
    ids = set(data.hobi_ids)
    hobi = list(db.scalars(select(Hobi).where(Hobi.id.in_(ids))))
    if len(hobi) != len(ids):
        raise HTTPException(422, "Ada hobi yang tidak valid")
    user.hobi = hobi
    db.commit()
    return sorted(hobi, key=lambda h: h.id)