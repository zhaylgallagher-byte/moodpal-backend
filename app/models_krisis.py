"""Catatan minimal saat sistem mendeteksi ungkapan krisis.

Sengaja TIDAK menyalin isi curhat. Hanya: siapa, kapan, dan curhatan mana.
Dipakai untuk riwayat pribadi dan tindak lanjut lembut, bukan untuk dilihat admin.
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models import utcnow


class KejadianKrisis(Base):
    __tablename__ = "kejadian_krisis"
    __table_args__ = (Index("ix_krisis_pengguna_waktu", "pengguna_id", "dicatat_pada"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pengguna_id: Mapped[int] = mapped_column(ForeignKey("pengguna.id", ondelete="CASCADE"))
    curhatan_id: Mapped[int | None] = mapped_column(ForeignKey("curhatan.id", ondelete="SET NULL"))
    dicatat_pada: Mapped[datetime] = mapped_column(DateTime, default=utcnow)