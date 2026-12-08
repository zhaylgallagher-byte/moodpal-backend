from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import Role


# --- autentikasi -------------------------------------------------------------
class RegisterIn(BaseModel):
    nama: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=64)
    hobi_ids: list[int] = Field(default_factory=list)

    @field_validator("nama")
    @classmethod
    def _rapikan_nama(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Nama minimal 2 karakter")
        return v

    @field_validator("password")
    @classmethod
    def _batas_bcrypt(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Kata sandi terlalu panjang (maksimal 72 byte)")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class HobiOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama: str
    email: EmailStr
    role: Role
    foto_profil: str | None = None
    hobi: list[HobiOut]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- hobi & mood -------------------------------------------------------------
class HobiIn(BaseModel):
    nama: str = Field(min_length=2, max_length=50)

    @field_validator("nama")
    @classmethod
    def _rapikan(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Nama hobi minimal 2 karakter")
        return v


class HobiSayaIn(BaseModel):
    hobi_ids: list[int] = Field(min_length=1)


class MoodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama: str
    skor: int
    deskripsi: str | None


class MoodIn(BaseModel):
    nama: str = Field(min_length=2, max_length=30)
    skor: int = Field(ge=1, le=5)
    deskripsi: str | None = Field(default=None, max_length=255)

    @field_validator("nama")
    @classmethod
    def _huruf_kecil(cls, v: str) -> str:
        v = v.strip().lower()
        if len(v) < 2:
            raise ValueError("Nama mood minimal 2 karakter")
        return v


# --- aktivitas ---------------------------------------------------------------
class AktivitasIn(BaseModel):
    hobi_id: int
    judul: str = Field(min_length=3, max_length=200)
    deskripsi: str | None = Field(default=None, max_length=2000)
    aktif: bool = True
    mood_ids: list[int] = Field(min_length=1)

    @field_validator("judul")
    @classmethod
    def _rapikan_judul(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Judul minimal 3 karakter")
        return v


class AktivitasOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    judul: str
    deskripsi: str | None
    aktif: bool
    hobi: HobiOut
    mood: list[MoodOut]


class AktivitasList(BaseModel):
    total: int
    items: list[AktivitasOut]