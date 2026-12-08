"""Jurnal harian. Mood pada jurnal ikut menjadi titik di riwayat mood."""
from datetime import date, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.grafik_logika import batas_utc, tanggal_lokal
from app.layanan_riwayat import MoodTidakDikenal, cari_mood  # noqa: F401  (MoodTidakDikenal dipakai router)
from app.models import Jurnal, Pengguna, RiwayatMood, SumberMood, utcnow


class JurnalTidakAda(Exception): ...
class TanggalDiMasaDepan(Exception): ...


def _waktu_titik(tanggal: date, hari_ini: date, offset_jam: int):
    """Jurnal hari ini dicatat 'sekarang'; jurnal tanggal lampau dicatat pukul 12.00 lokal hari itu."""
    if tanggal == hari_ini:
        return utcnow()
    return batas_utc(tanggal, offset_jam) + timedelta(hours=12)


def _milik(db: Session, user: Pengguna, jurnal_id: int) -> Jurnal:
    j = db.get(Jurnal, jurnal_id)
    if j is None or j.pengguna_id != user.id:
        raise JurnalTidakAda()  # sengaja sama dengan "tidak ada" agar tidak membocorkan
    return j


def tambah_jurnal(db: Session, user: Pengguna, judul: str | None, isi: str, mood_nama: str | None,
                  tanggal: date | None, offset_jam: int) -> Jurnal:
    mood = cari_mood(db, mood_nama) if mood_nama else None
    hari_ini = tanggal_lokal(utcnow(), offset_jam)
    tanggal = tanggal or hari_ini
    if tanggal > hari_ini:
        raise TanggalDiMasaDepan()

    j = Jurnal(pengguna_id=user.id, judul=judul, isi=isi, mood_id=mood.id if mood else None, tanggal=tanggal)
    db.add(j)
    db.flush()
    if mood:
        db.add(
            RiwayatMood(
                pengguna_id=user.id,
                mood_id=mood.id,
                sumber=SumberMood.jurnal,
                jurnal_id=j.id,
                dicatat_pada=_waktu_titik(tanggal, hari_ini, offset_jam),
            )
        )
    db.commit()
    return j


def ubah_jurnal(db: Session, user: Pengguna, jurnal_id: int, judul: str | None, isi: str,
                mood_nama: str | None, tanggal: date | None, offset_jam: int) -> Jurnal:
    j = _milik(db, user, jurnal_id)
    mood = cari_mood(db, mood_nama) if mood_nama else None
    hari_ini = tanggal_lokal(utcnow(), offset_jam)
    tanggal_baru = tanggal or j.tanggal
    if tanggal_baru > hari_ini:
        raise TanggalDiMasaDepan()
    tanggal_berubah = tanggal_baru != j.tanggal

    j.judul, j.isi, j.tanggal = judul, isi, tanggal_baru
    j.mood_id = mood.id if mood else None

    titik = db.scalar(select(RiwayatMood).where(RiwayatMood.jurnal_id == j.id))
    if mood:
        if titik is None:
            db.add(
                RiwayatMood(
                    pengguna_id=user.id,
                    mood_id=mood.id,
                    sumber=SumberMood.jurnal,
                    jurnal_id=j.id,
                    dicatat_pada=_waktu_titik(tanggal_baru, hari_ini, offset_jam),
                )
            )
        else:
            titik.mood_id = mood.id
            if tanggal_berubah:
                titik.dicatat_pada = _waktu_titik(tanggal_baru, hari_ini, offset_jam)
    elif titik is not None:
        db.delete(titik)  # mood dicabut dari jurnal, jadi titiknya ikut dicabut
    db.commit()
    db.refresh(j)
    return j


def hapus_jurnal(db: Session, user: Pengguna, jurnal_id: int) -> None:
    """Menghapus jurnal. Titik mood di grafik tetap ada, hanya tautannya ke jurnal dilepas."""
    j = _milik(db, user, jurnal_id)
    db.execute(update(RiwayatMood).where(RiwayatMood.jurnal_id == j.id).values(jurnal_id=None))
    db.delete(j)
    db.commit()


def ambil_jurnal(db: Session, user: Pengguna, jurnal_id: int) -> Jurnal:
    return _milik(db, user, jurnal_id)


def daftar_jurnal(db: Session, user: Pengguna, dari: date | None, sampai: date | None,
                  limit: int, offset: int) -> tuple[int, list[Jurnal]]:
    kondisi = [Jurnal.pengguna_id == user.id]
    if dari:
        kondisi.append(Jurnal.tanggal >= dari)
    if sampai:
        kondisi.append(Jurnal.tanggal <= sampai)
    total = db.scalar(select(func.count()).select_from(Jurnal).where(*kondisi)) or 0
    items = list(
        db.scalars(
            select(Jurnal)
            .where(*kondisi)
            .order_by(Jurnal.tanggal.desc(), Jurnal.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return total, items