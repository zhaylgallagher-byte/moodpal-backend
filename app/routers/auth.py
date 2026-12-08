import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Hobi, Pengguna, Role
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from app.security import DUMMY_HASH, create_access_token, hash_password, verify_password
import secrets
from app.upload_aman import FOLDER_UPLOAD, baca_foto_aman


router = APIRouter(prefix="/auth", tags=["Autentikasi"])

FOLDER_UPLOAD.mkdir(parents=True, exist_ok=True)  # folder harus ada saat server menyala (dipakai StaticFiles)


class UpdateProfilIn(BaseModel):
    nama: str = Field(min_length=2, max_length=100)

    @field_validator("nama")
    @classmethod
    def _rapikan_nama(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Nama minimal 2 karakter")
        return v


class GantiPasswordIn(BaseModel):
    password_lama: str = Field(min_length=1, max_length=128)
    password_baru: str = Field(min_length=8, max_length=64)

    @field_validator("password_baru")
    @classmethod
    def _batas_bcrypt(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Kata sandi terlalu panjang (maksimal 72 byte)")
        return v


def _token_response(user: Pengguna) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    """Daftar akun Masyarakat Umum (UC001)."""
    email = data.email.lower()
    if db.scalar(select(Pengguna.id).where(Pengguna.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email sudah terdaftar")

    hobi: list[Hobi] = []
    ids = set(data.hobi_ids)
    if ids:
        hobi = list(db.scalars(select(Hobi).where(Hobi.id.in_(ids))))
        if len(hobi) != len(ids):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ada hobi yang tidak valid")

    user = Pengguna(
        nama=data.nama,
        email=email,
        password_hash=hash_password(data.password),
        role=Role.user,
        hobi=hobi,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email sudah terdaftar")
    db.refresh(user)
    return _token_response(user)


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    """Login untuk Masyarakat Umum maupun Administrator (UC001)."""
    user = db.scalar(select(Pengguna).where(Pengguna.email == data.email.lower()))
    cocok = verify_password(data.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not cocok or not user.aktif:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Email atau kata sandi salah",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _token_response(user)


@router.get("/me", response_model=UserOut)
def me(user: Pengguna = Depends(get_current_user)):
    """Melihat data profil pengguna saat ini."""
    return user


@router.delete("/me", status_code=204)
def hapus_akun(user: Pengguna = Depends(get_current_user), db: Session = Depends(get_db)):
    """Hapus akun beserta seluruh datanya: curhat, jurnal, riwayat mood, rekomendasi, dan token perangkat."""
    _hapus_file_foto(user.foto_profil)
    db.delete(user)
    db.commit()
    return Response(status_code=204)


@router.put("/me", response_model=UserOut)
def update_profil(
    data: UpdateProfilIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mengubah nama profil pengguna."""
    user.nama = data.nama
    db.commit()
    db.refresh(user)
    return user


@router.put("/me/password", response_model=dict)
def ganti_password(
    data: GantiPasswordIn,
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mengubah kata sandi pengguna dengan memverifikasi kata sandi lama."""
    if not verify_password(data.password_lama, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Kata sandi lama tidak sesuai")

    user.password_hash = hash_password(data.password_baru)
    db.commit()
    return {"status": "ok", "pesan": "Kata sandi berhasil diperbarui"}


def _hapus_file_foto(url_foto: str | None) -> None:
    """Hapus file foto lama. Hanya file di dalam folder unggahan yang boleh dihapus."""
    if not url_foto:
        return
    jalur = Path(url_foto.lstrip("/"))
    try:
        if jalur.exists() and jalur.resolve().parent == FOLDER_UPLOAD.resolve():
            os.remove(jalur)
    except OSError:
        pass


@router.post("/me/foto", response_model=UserOut)
async def upload_foto_profil(
    foto: UploadFile = File(...),
    user: Pengguna = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mengunggah foto profil (JPG, PNG, atau WEBP), maksimal 5 MB. Disimpan permanen di database."""
    isi_bytes, jenis_mime = await baca_foto_aman(foto)

    _hapus_file_foto(user.foto_profil)
    user.foto_data = isi_bytes
    user.foto_mime = jenis_mime
    # Tambahkan parameter ?v= acak agar cache gambar di HP/Browser langsung refresh saat ganti foto
    user.foto_profil = f"/auth/foto/{user.id}?v={secrets.token_hex(4)}"
    db.commit()
    db.refresh(user)
    return user


@router.get("/foto/{user_id}")
def ambil_foto_profil(user_id: int, db: Session = Depends(get_db)):
    """Menyajikan foto profil pengguna langsung dari database."""
    user = db.get(Pengguna, user_id)
    if user is None or not user.foto_data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto profil tidak ditemukan")
    return Response(
        content=user.foto_data,
        media_type=user.foto_mime or "image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )
