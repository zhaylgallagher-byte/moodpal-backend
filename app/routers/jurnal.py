"""Jurnal harian (UC008). Isi jurnal bersifat pribadi: tidak dikirim ke model chat dan tidak terlihat admin."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.chat import persona
from app.database import get_db
from app.deps import get_current_user
from app.layanan_jurnal import (
    JurnalTidakAda,
    MoodTidakDikenal,
    TanggalDiMasaDepan,
    ambil_jurnal,
    daftar_jurnal,
    hapus_jurnal,
    tambah_jurnal,
    ubah_jurnal,
)
from app.models import Jurnal, Pengguna
from app.nlp.krisis import terindikasi_krisis
from app.routers.curhat import BantuanOut
from app.schemas import MoodOut

router = APIRouter(prefix="/jurnal", tags=["Jurnal"])


class JurnalIn(BaseModel):
    judul: str | None = Field(default=None, max_length=150)
    isi: str = Field(min_length=1, max_length=10000)
    mood: str | None = Field(default=None, max_length=30)
    tanggal: date | None = None  # kosong: hari ini (saat membuat) atau tidak berubah (saat mengubah)
    utc_offset_jam: int = Field(default=8, ge=-12, le=14)

    @field_validator("isi")
    @classmethod
    def _isi_tidak_kosong(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Isi jurnal tidak boleh kosong")
        return v

    @field_validator("judul")
    @classmethod
    def _rapikan_judul(cls, v: str | None) -> str | None:
        return (v or "").strip() or None


class JurnalOut(BaseModel):
    id: int
    judul: str | None
    isi: str
    mood: MoodOut | None
    tanggal: date
    dibuat_pada: datetime
    diubah_pada: datetime
    risiko_krisis: bool = False  # hanya terisi saat membuat atau mengubah jurnal
    bantuan: BantuanOut | None = None


class JurnalRingkasOut(BaseModel):
    id: int
    judul: str | None
    cuplikan: str
    mood: str | None
    tanggal: date


class JurnalDaftarOut(BaseModel):
    total: int
    items: list[JurnalRingkasOut]


def _keluaran(j: Jurnal, krisis: bool = False) -> JurnalOut:
    return JurnalOut(
        id=j.id,
        judul=j.judul,
        isi=j.isi,
        mood=MoodOut.model_validate(j.mood) if j.mood else None,
        tanggal=j.tanggal,
        dibuat_pada=j.dibuat_pada,
        diubah_pada=j.diubah_pada,
        risiko_krisis=krisis,
        bantuan=BantuanOut(**persona.BANTUAN_KRISIS) if krisis else None,
    )


def _krisis(data: JurnalIn) -> bool:
    """Jaring pengaman yang sama dengan curhat. Teks jurnal tidak dikirim ke mana pun."""
    return terindikasi_krisis(f"{data.judul or ''} {data.isi}")


def _tidak_ada() -> HTTPException:
    return HTTPException(404, "Jurnal tidak ditemukan")


@router.post("", response_model=JurnalOut, status_code=201)
def buat(data: JurnalIn, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        j = tambah_jurnal(db, user, data.judul, data.isi, data.mood, data.tanggal, data.utc_offset_jam)
    except MoodTidakDikenal:
        raise HTTPException(422, "Mood tidak dikenal")
    except TanggalDiMasaDepan:
        raise HTTPException(422, "Tanggal jurnal tidak boleh di masa depan")
    return _keluaran(j, _krisis(data))


@router.get("", response_model=JurnalDaftarOut)
def daftar(
    dari: date | None = None,
    sampai: date | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total, items = daftar_jurnal(db, user, dari, sampai, limit, offset)
    return JurnalDaftarOut(
        total=total,
        items=[
            JurnalRingkasOut(
                id=j.id,
                judul=j.judul,
                cuplikan=j.isi[:140],
                mood=j.mood.nama if j.mood else None,
                tanggal=j.tanggal,
            )
            for j in items
        ],
    )


@router.get("/{jurnal_id}", response_model=JurnalOut)
def detail(jurnal_id: int, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return _keluaran(ambil_jurnal(db, user, jurnal_id))
    except JurnalTidakAda:
        raise _tidak_ada()


@router.put("/{jurnal_id}", response_model=JurnalOut)
def ubah(jurnal_id: int, data: JurnalIn, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Mengganti isi jurnal. Kirim mood null untuk mencabut mood dari jurnal."""
    try:
        j = ubah_jurnal(db, user, jurnal_id, data.judul, data.isi, data.mood, data.tanggal, data.utc_offset_jam)
    except JurnalTidakAda:
        raise _tidak_ada()
    except MoodTidakDikenal:
        raise HTTPException(422, "Mood tidak dikenal")
    except TanggalDiMasaDepan:
        raise HTTPException(422, "Tanggal jurnal tidak boleh di masa depan")
    return _keluaran(j, _krisis(data))


@router.delete("/{jurnal_id}", status_code=204)
def hapus(jurnal_id: int, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Menghapus jurnal. Titik mood di grafik tetap ada."""
    try:
        hapus_jurnal(db, user, jurnal_id)
    except JurnalTidakAda:
        raise _tidak_ada()
    return Response(status_code=204)