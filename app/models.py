import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Table,
    Text,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def today() -> date:
    return utcnow().date()


class Role(str, enum.Enum):
    user = "user"  # Masyarakat Umum
    admin = "admin"  # Administrator


class SumberMood(str, enum.Enum):
    curhat = "curhat"  # hasil deteksi dari curhatan
    manual = "manual"  # pengguna memilih mood sendiri
    jurnal = "jurnal"  # mood yang dipilih saat menulis jurnal


class JenisNotifikasi(str, enum.Enum):
    harian = "harian"
    perhatian = "perhatian"


class StatusKirim(str, enum.Enum):
    menunggu = "menunggu"
    terkirim = "terkirim"
    gagal = "gagal"
    tidak_ada_perangkat = "tidak_ada_perangkat"  # pengguna belum daftarkan HP, jadi memang belum terkirim


# --- tabel penghubung (many-to-many) -------------------------------------
pengguna_hobi = Table(
    "pengguna_hobi",
    Base.metadata,
    Column("pengguna_id", Integer, ForeignKey("pengguna.id", ondelete="CASCADE"), primary_key=True),
    Column("hobi_id", Integer, ForeignKey("hobi.id", ondelete="CASCADE"), primary_key=True),
)

aktivitas_mood = Table(
    "aktivitas_mood",
    Base.metadata,
    Column("aktivitas_id", Integer, ForeignKey("aktivitas.id", ondelete="CASCADE"), primary_key=True),
    Column("mood_id", Integer, ForeignKey("mood.id", ondelete="CASCADE"), primary_key=True),
)


# --- tabel utama ----------------------------------------------------------
class Pengguna(Base):
    __tablename__ = "pengguna"

    id: Mapped[int] = mapped_column(primary_key=True)
    nama: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="role_pengguna", native_enum=False, length=20), default=Role.user
    )
    foto_profil: Mapped[str | None] = mapped_column(String(255), default=None)
    foto_data: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    foto_mime: Mapped[str | None] = mapped_column(String(50), default=None)
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    notifikasi_aktif: Mapped[bool] = mapped_column(Boolean, default=True)
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    hobi: Mapped[list["Hobi"]] = relationship(secondary=pengguna_hobi, back_populates="pengguna")


class Hobi(Base):
    __tablename__ = "hobi"

    id: Mapped[int] = mapped_column(primary_key=True)
    nama: Mapped[str] = mapped_column(String(50), unique=True)

    pengguna: Mapped[list[Pengguna]] = relationship(secondary=pengguna_hobi, back_populates="hobi")
    aktivitas: Mapped[list["Aktivitas"]] = relationship(back_populates="hobi")


class Mood(Base):
    __tablename__ = "mood"

    id: Mapped[int] = mapped_column(primary_key=True)
    nama: Mapped[str] = mapped_column(String(30), unique=True)
    # Skor 1 (paling buruk) sampai 5 (paling baik); dipakai untuk grafik & deteksi pola menurun.
    skor: Mapped[int] = mapped_column(SmallInteger)
    deskripsi: Mapped[str | None] = mapped_column(String(255))

    aktivitas: Mapped[list["Aktivitas"]] = relationship(secondary=aktivitas_mood, back_populates="mood")


class Aktivitas(Base):
    __tablename__ = "aktivitas"

    id: Mapped[int] = mapped_column(primary_key=True)
    hobi_id: Mapped[int] = mapped_column(ForeignKey("hobi.id", ondelete="RESTRICT"), index=True)
    judul: Mapped[str] = mapped_column(String(200))
    deskripsi: Mapped[str | None] = mapped_column(Text)
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)

    hobi: Mapped[Hobi] = relationship(back_populates="aktivitas")
    mood: Mapped[list[Mood]] = relationship(secondary=aktivitas_mood, back_populates="aktivitas")


class Curhatan(Base):
    """Satu giliran percakapan: teks pengguna + balasan chatbot.

    Giliran dalam satu percakapan dikelompokkan lewat sesi_id.
    """

    __tablename__ = "curhatan"
    __table_args__ = (Index("ix_curhatan_pengguna_dibuat", "pengguna_id", "dibuat_pada"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pengguna_id: Mapped[int] = mapped_column(ForeignKey("pengguna.id", ondelete="CASCADE"))
    sesi_id: Mapped[str] = mapped_column(String(36), index=True)
    teks: Mapped[str] = mapped_column(Text)
    balasan_bot: Mapped[str | None] = mapped_column(Text)
    mood_id: Mapped[int | None] = mapped_column(ForeignKey("mood.id", ondelete="SET NULL"))
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    mood: Mapped[Mood | None] = relationship()


class Rekomendasi(Base):
    __tablename__ = "rekomendasi"

    id: Mapped[int] = mapped_column(primary_key=True)
    pengguna_id: Mapped[int] = mapped_column(ForeignKey("pengguna.id", ondelete="CASCADE"), index=True)
    aktivitas_id: Mapped[int] = mapped_column(ForeignKey("aktivitas.id", ondelete="CASCADE"))
    mood_id: Mapped[int] = mapped_column(ForeignKey("mood.id", ondelete="CASCADE"))
    curhatan_id: Mapped[int | None] = mapped_column(ForeignKey("curhatan.id", ondelete="SET NULL"))
    dipilih: Mapped[bool] = mapped_column(Boolean, default=False)
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    aktivitas: Mapped[Aktivitas] = relationship()
    mood: Mapped[Mood] = relationship()
    feedback: Mapped["Feedback | None"] = relationship(back_populates="rekomendasi", uselist=False)


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True)
    rekomendasi_id: Mapped[int] = mapped_column(ForeignKey("rekomendasi.id", ondelete="CASCADE"), unique=True)
    membantu: Mapped[bool] = mapped_column(Boolean)  # True = membantu, False = tidak membantu
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    rekomendasi: Mapped[Rekomendasi] = relationship(back_populates="feedback")


class PerangkatToken(Base):
    __tablename__ = "perangkat_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    pengguna_id: Mapped[int] = mapped_column(ForeignKey("pengguna.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(255), unique=True)  # token FCM
    platform: Mapped[str] = mapped_column(String(20), default="android")
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    diperbarui_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Notifikasi(Base):
    __tablename__ = "notifikasi"
    __table_args__ = (Index("ix_notifikasi_pengguna_dibuat", "pengguna_id", "dibuat_pada"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pengguna_id: Mapped[int] = mapped_column(ForeignKey("pengguna.id", ondelete="CASCADE"))
    jenis: Mapped[JenisNotifikasi] = mapped_column(
        Enum(JenisNotifikasi, name="jenis_notifikasi", native_enum=False, length=20)
    )
    judul: Mapped[str] = mapped_column(String(150))
    isi: Mapped[str] = mapped_column(Text)
    status_kirim: Mapped[StatusKirim] = mapped_column(
        Enum(StatusKirim, name="status_kirim", native_enum=False, length=20), default=StatusKirim.menunggu
    )
    jumlah_percobaan: Mapped[int] = mapped_column(SmallInteger, default=0)  # maks. 3 pengiriman ulang (UC009)
    sudah_dibaca: Mapped[bool] = mapped_column(Boolean, default=False)
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    dikirim_pada: Mapped[datetime | None] = mapped_column(DateTime)


# --- tambahan: jurnal & catat mood manual -----------------------------------
class Jurnal(Base):
    __tablename__ = "jurnal"
    __table_args__ = (Index("ix_jurnal_pengguna_tanggal", "pengguna_id", "tanggal"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pengguna_id: Mapped[int] = mapped_column(ForeignKey("pengguna.id", ondelete="CASCADE"))
    judul: Mapped[str | None] = mapped_column(String(150))
    isi: Mapped[str] = mapped_column(Text)
    mood_id: Mapped[int | None] = mapped_column(ForeignKey("mood.id", ondelete="SET NULL"))
    tanggal: Mapped[date] = mapped_column(Date, default=today)
    dibuat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    diubah_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    mood: Mapped[Mood | None] = relationship()


class RiwayatMood(Base):
    """Satu titik pada grafik mood, dari curhat, catat manual, atau jurnal."""

    __tablename__ = "riwayat_mood"
    __table_args__ = (Index("ix_riwayat_pengguna_waktu", "pengguna_id", "dicatat_pada"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pengguna_id: Mapped[int] = mapped_column(ForeignKey("pengguna.id", ondelete="CASCADE"))
    mood_id: Mapped[int] = mapped_column(ForeignKey("mood.id", ondelete="CASCADE"))
    sumber: Mapped[SumberMood] = mapped_column(
        Enum(SumberMood, name="sumber_mood", native_enum=False, length=20)
    )
    catatan: Mapped[str | None] = mapped_column(String(255))
    curhatan_id: Mapped[int | None] = mapped_column(ForeignKey("curhatan.id", ondelete="SET NULL"))
    # SET NULL: titik mood tetap ada di grafik walau jurnalnya dihapus.
    jurnal_id: Mapped[int | None] = mapped_column(ForeignKey("jurnal.id", ondelete="SET NULL"))
    dicatat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    mood: Mapped[Mood] = relationship()