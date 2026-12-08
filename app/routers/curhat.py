"""Curhat ke teman curhat MoodPal (UC003 dan UC004)."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.chat.layanan import SesiTidakDitemukan, hapus_sesi, proses_curhat
from app.database import get_db
from app.deps import get_current_user
from app.models import Curhatan, Pengguna
from app.schemas import MoodOut

router = APIRouter(prefix="/curhat", tags=["Curhat"])


class CurhatIn(BaseModel):
    teks: str = Field(min_length=1, max_length=2000)
    sesi_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{8,36}$")

    @field_validator("teks")
    @classmethod
    def _tidak_kosong(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Teks tidak boleh kosong")
        return v


class BantuanLayanan(BaseModel):
    nama: str
    telepon: str
    tautan: str | None
    keterangan: str


class BantuanOut(BaseModel):
    pesan: str
    layanan: list[BantuanLayanan]
    diperiksa: str


class CurhatOut(BaseModel):
    sesi_id: str
    balasan: str
    mode: str  # "llm" atau "template"
    mood: MoodOut | None  # None bila model kurang yakin atau ada tanda krisis
    yakin: bool
    risiko_krisis: bool  # True: tampilkan kartu bantuan, jangan tampilkan rekomendasi aktivitas
    bantuan: BantuanOut | None
    tawarkan_rekomendasi: bool


class PesanOut(BaseModel):
    id: int
    teks: str
    balasan: str | None
    mood: str | None
    dibuat_pada: datetime


class SesiOut(BaseModel):
    sesi_id: str
    mulai: datetime
    terakhir: datetime
    jumlah: int


@router.post("", response_model=CurhatOut)
def kirim_curhat(
    data: CurhatIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        h = proses_curhat(db, user, data.teks, data.sesi_id)
    except SesiTidakDitemukan:
        raise HTTPException(404, "Sesi tidak ditemukan")
    return CurhatOut(
        sesi_id=h.sesi_id,
        balasan=h.balasan,
        mode=h.mode,
        mood=MoodOut.model_validate(h.mood) if h.mood else None,
        yakin=h.yakin,
        risiko_krisis=h.risiko_krisis,
        bantuan=BantuanOut(**h.bantuan) if h.bantuan else None,
        tawarkan_rekomendasi=h.tawarkan_rekomendasi,
    )


@router.get("", response_model=list[SesiOut])
def daftar_sesi(user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    q = (
        select(
            Curhatan.sesi_id,
            func.min(Curhatan.dibuat_pada),
            func.max(Curhatan.dibuat_pada),
            func.count(Curhatan.id),
        )
        .where(Curhatan.pengguna_id == user.id)
        .group_by(Curhatan.sesi_id)
        .order_by(func.max(Curhatan.dibuat_pada).desc())
        .limit(50)
    )
    return [SesiOut(sesi_id=s, mulai=a, terakhir=b, jumlah=c) for s, a, b, c in db.execute(q)]


@router.get("/{sesi_id}", response_model=list[PesanOut])
def riwayat_sesi(sesi_id: str, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    baris = list(
        db.scalars(
            select(Curhatan)
            .where(Curhatan.pengguna_id == user.id, Curhatan.sesi_id == sesi_id)
            .order_by(Curhatan.id)
        )
    )
    if not baris:
        raise HTTPException(404, "Sesi tidak ditemukan")
    return [
        PesanOut(
            id=b.id,
            teks=b.teks,
            balasan=b.balasan_bot,
            mood=b.mood.nama if b.mood else None,
            dibuat_pada=b.dibuat_pada,
        )
        for b in baris
    ]


@router.delete("/{sesi_id}", status_code=204)
def hapus_percakapan(sesi_id: str, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Hak pengguna: hapus percakapannya kapan saja."""
    if not hapus_sesi(db, user, sesi_id):
        raise HTTPException(404, "Sesi tidak ditemukan")
    return Response(status_code=204)