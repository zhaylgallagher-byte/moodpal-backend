"""Catat mood manual, riwayat, grafik, dan ringkasan mood (UC008)."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.chat import persona
from app.database import get_db
from app.deps import get_current_user
from app.layanan_riwayat import (
    GrafikOut,
    MoodTidakDikenal,
    PoinMoodOut,
    RingkasanOut,
    TitikTidakAda,
    ambil_grafik,
    ambil_ringkasan,
    catat_mood,
    daftar_riwayat,
    hapus_titik,
)
from app.models import Pengguna
from app.nlp.krisis import terindikasi_krisis
from app.routers.curhat import BantuanOut

router = APIRouter(prefix="/riwayat-mood", tags=["Riwayat Mood"])

OffsetJam = Query(default=8, ge=-12, le=14, description="Selisih jam perangkat dari UTC (WITA = 8)")


class CatatMoodIn(BaseModel):
    mood: str = Field(min_length=2, max_length=30)
    catatan: str | None = Field(default=None, max_length=255)


class CatatMoodOut(PoinMoodOut):
    risiko_krisis: bool = False
    bantuan: BantuanOut | None = None


@router.post("", response_model=CatatMoodOut, status_code=201)
def catat(data: CatatMoodIn, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Catat mood hari ini secara manual, tanpa lewat chatbot."""
    try:
        titik = catat_mood(db, user, data.mood, data.catatan)
    except MoodTidakDikenal:
        raise HTTPException(422, "Mood tidak dikenal")
    krisis = bool(data.catatan) and terindikasi_krisis(data.catatan)
    dasar = PoinMoodOut.model_validate(titik).model_dump()
    return CatatMoodOut(
        **dasar,
        risiko_krisis=krisis,
        bantuan=BantuanOut(**persona.BANTUAN_KRISIS) if krisis else None,
    )


@router.get("", response_model=list[PoinMoodOut])
def daftar(
    dari: date | None = None,
    sampai: date | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    utc_offset_jam: int = OffsetJam,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return daftar_riwayat(db, user, dari, sampai, limit, offset, utc_offset_jam)


@router.get("/grafik", response_model=GrafikOut)
def grafik(
    periode: Literal["harian", "mingguan"] = "harian",
    jumlah: int | None = Query(default=None, ge=1, le=90, description="Jumlah hari (harian) atau pekan (mingguan)"),
    utc_offset_jam: int = OffsetJam,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Titik grafik per hari atau per pekan. Hari/pekan tanpa catatan tetap muncul dengan rata_rata null."""
    if jumlah is None:
        jumlah = 7 if periode == "harian" else 8
    if periode == "mingguan" and jumlah > 26:
        raise HTTPException(422, "Maksimal 26 pekan")
    return ambil_grafik(db, user, periode, jumlah, utc_offset_jam)


@router.get("/ringkasan", response_model=RingkasanOut)
def ringkasan(
    hari: int = Query(default=7, ge=3, le=30),
    utc_offset_jam: int = OffsetJam,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rata-rata, tren, mood terbanyak, runtutan hari mencatat, dan penanda pola menurun."""
    return ambil_ringkasan(db, user, hari, utc_offset_jam)


@router.delete("/{titik_id}", status_code=204)
def hapus(titik_id: int, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        hapus_titik(db, user, titik_id)
    except TitikTidakAda:
        raise HTTPException(404, "Catatan tidak ditemukan")
    return Response(status_code=204)