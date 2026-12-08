"""Rekomendasi aktivitas (UC006) dan umpan balik (UC007)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.layanan_rekomendasi import (
    KartuOut,
    MoodBelumTerdeteksi,
    MoodTidakDikenal,
    PercakapanSedangBerat,
    RekomendasiOut,
    RekomendasiTidakAda,
    SesiTidakAda,
    TidakAdaSaranLain,
    beri_umpan_balik,
    buat_rekomendasi,
    ganti_saran,
    riwayat,
    tambah_hobi_dari,
    tandai_dipilih,
    tentukan_mood,
)
from app.models import Pengguna
from app.schemas import HobiOut

router = APIRouter(prefix="/rekomendasi", tags=["Rekomendasi"])


class PermintaanIn(BaseModel):
    mood: str | None = Field(default=None, max_length=30)
    sesi_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{8,36}$")

    @model_validator(mode="after")
    def _salah_satu(self):
        if not self.mood and not self.sesi_id:
            raise ValueError("Isi 'mood' atau 'sesi_id'")
        return self


class UmpanBalikIn(BaseModel):
    membantu: bool


def _tidak_ada() -> HTTPException:
    return HTTPException(404, "Rekomendasi tidak ditemukan")


@router.post("", response_model=RekomendasiOut)
def minta_rekomendasi(
    data: PermintaanIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Satu kartu per hobi yang cocok dengan mood, plus ide hobi lain.

    Mood diambil dari 'mood' (nama) atau dari percakapan ('sesi_id').
    """
    try:
        mood, curhatan_id = tentukan_mood(db, user, data.mood, data.sesi_id)
    except SesiTidakAda:
        raise HTTPException(404, "Sesi tidak ditemukan")
    except PercakapanSedangBerat:
        raise HTTPException(
            409,
            "Percakapan ini sedang membahas hal yang berat, jadi saran kegiatan ditunda. "
            "Kalau kamu butuh bantuan, lihat layanan bantuan di aplikasi.",
        )
    except MoodTidakDikenal:
        raise HTTPException(422, "Mood tidak dikenal")
    except MoodBelumTerdeteksi:
        raise HTTPException(422, "Belum ada mood yang terdeteksi di percakapan ini. Kirim 'mood' secara manual.")
    return buat_rekomendasi(db, user, mood, curhatan_id)


@router.get("/riwayat", response_model=list[KartuOut])
def riwayat_rekomendasi(
    batas: int = Query(default=20, ge=1, le=100),
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return riwayat(db, user, batas)


@router.post("/{rekomendasi_id}/ganti", response_model=KartuOut)
def ganti(rekomendasi_id: int, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Tombol 'Ganti saran': aktivitas lain dari hobi dan mood yang sama."""
    try:
        return ganti_saran(db, user, rekomendasi_id)
    except RekomendasiTidakAda:
        raise _tidak_ada()
    except TidakAdaSaranLain:
        raise HTTPException(409, "Belum ada saran lain untuk hobi ini")


@router.post("/{rekomendasi_id}/pilih", response_model=KartuOut)
def pilih(rekomendasi_id: int, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Pengguna memutuskan mencoba aktivitas ini."""
    try:
        return tandai_dipilih(db, user, rekomendasi_id)
    except RekomendasiTidakAda:
        raise _tidak_ada()


@router.post("/{rekomendasi_id}/umpan-balik", response_model=KartuOut)
def umpan_balik(
    rekomendasi_id: int,
    data: UmpanBalikIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Jempol atas atau bawah. Boleh diubah kapan saja."""
    try:
        return beri_umpan_balik(db, user, rekomendasi_id, data.membantu)
    except RekomendasiTidakAda:
        raise _tidak_ada()


@router.post("/{rekomendasi_id}/tambah-hobi", response_model=list[HobiOut])
def tambah_hobi(rekomendasi_id: int, user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Untuk kartu 'coba hal lain': tambahkan hobinya ke hobi pengguna. Mengembalikan daftar hobi terbaru."""
    try:
        return tambah_hobi_dari(db, user, rekomendasi_id)
    except RekomendasiTidakAda:
        raise _tidak_ada()