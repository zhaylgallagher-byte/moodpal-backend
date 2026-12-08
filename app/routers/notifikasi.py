"""Router endpoint untuk mengelola token perangkat dan notifikasi pengguna."""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.layanan_notifikasi import (
    NotifikasiTidakDitemukan,
    daftar_notifikasi,
    hapus_token_perangkat,
    set_notifikasi_aktif,
    simpan_atau_perbarui_token,
    tandai_dibaca,
    tandai_semua_dibaca,
)
from app.models import JenisNotifikasi, Pengguna, StatusKirim

router = APIRouter(prefix="/notifikasi", tags=["Notifikasi"])


class PerangkatTokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=255, description="FCM device token")
    platform: str = Field(default="android", max_length=20, description="Platform perangkat (android/ios/web)")


class PerangkatTokenOut(BaseModel):
    token: str
    platform: str
    dibuat_pada: datetime
    diperbarui_pada: datetime


class NotifikasiOut(BaseModel):
    id: int
    jenis: JenisNotifikasi
    judul: str
    isi: str
    status_kirim: StatusKirim
    sudah_dibaca: bool
    dibuat_pada: datetime
    dikirim_pada: datetime | None


class NotifikasiListOut(BaseModel):
    total: int
    total_belum_dibaca: int
    items: list[NotifikasiOut]


class TokenDeleteIn(BaseModel):
    token: str = Field(min_length=10, max_length=255)


class PreferensiNotifikasiIn(BaseModel):
    aktif: bool


class PreferensiNotifikasiOut(BaseModel):
    notifikasi_aktif: bool


@router.post("/token", response_model=PerangkatTokenOut, status_code=status.HTTP_200_OK)
def daftarkan_token_perangkat(
    data: PerangkatTokenIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mendaftarkan atau memperbarui token FCM perangkat pengguna."""
    perangkat = simpan_atau_perbarui_token(db, user, token=data.token, platform=data.platform)
    return PerangkatTokenOut(
        token=perangkat.token,
        platform=perangkat.platform,
        dibuat_pada=perangkat.dibuat_pada,
        diperbarui_pada=perangkat.diperbarui_pada,
    )


@router.delete("/token", status_code=status.HTTP_204_NO_CONTENT)
def unregister_token_perangkat(
    data: TokenDeleteIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Menghapus token perangkat tertentu saat pengguna logout."""
    sukses = hapus_token_perangkat(db, user, data.token)
    if not sukses:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Token perangkat tidak ditemukan")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/preferensi", response_model=PreferensiNotifikasiOut)
def ubah_preferensi_notifikasi(
    data: PreferensiNotifikasiIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Menyalakan atau mematikan seluruh notifikasi MoodPal untuk akun ini."""
    user = set_notifikasi_aktif(db, user, data.aktif)
    return PreferensiNotifikasiOut(notifikasi_aktif=user.notifikasi_aktif)


@router.get("/preferensi", response_model=PreferensiNotifikasiOut)
def lihat_preferensi_notifikasi(user: Pengguna = Depends(get_current_user)):
    """Melihat status saklar notifikasi akun ini."""
    return PreferensiNotifikasiOut(notifikasi_aktif=user.notifikasi_aktif)


@router.get("", response_model=NotifikasiListOut)
def ambil_daftar_notifikasi(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    hanya_belum_dibaca: bool = Query(default=False),
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mengambil daftar notifikasi pengguna beserta jumlah belum dibaca."""
    items, total, belum_dibaca = daftar_notifikasi(
        db, user, limit=limit, offset=offset, hanya_belum_dibaca=hanya_belum_dibaca
    )
    return NotifikasiListOut(
        total=total,
        total_belum_dibaca=belum_dibaca,
        items=[
            NotifikasiOut(
                id=n.id,
                jenis=n.jenis,
                judul=n.judul,
                isi=n.isi,
                status_kirim=n.status_kirim,
                sudah_dibaca=n.sudah_dibaca,
                dibuat_pada=n.dibuat_pada,
                dikirim_pada=n.dikirim_pada,
            )
            for n in items
        ],
    )


@router.put("/{notifikasi_id}/baca", response_model=NotifikasiOut)
def baca_satu_notifikasi(
    notifikasi_id: int,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Menandai satu notifikasi sebagai telah dibaca."""
    try:
        notif = tandai_dibaca(db, user, notifikasi_id)
    except NotifikasiTidakDitemukan:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notifikasi tidak ditemukan")
    return NotifikasiOut(
        id=notif.id,
        jenis=notif.jenis,
        judul=notif.judul,
        isi=notif.isi,
        status_kirim=notif.status_kirim,
        sudah_dibaca=notif.sudah_dibaca,
        dibuat_pada=notif.dibuat_pada,
        dikirim_pada=notif.dikirim_pada,
    )


@router.put("/baca-semua", response_model=dict)
def baca_semua_notifikasi(
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Menandai semua notifikasi pengguna sebagai telah dibaca."""
    jumlah = tandai_semua_dibaca(db, user)
    return {"status": "ok", "jumlah_diperbarui": jumlah}