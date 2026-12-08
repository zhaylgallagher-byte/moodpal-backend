"""Riwayat mood: catat manual, daftar, grafik, dan ringkasan."""
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.grafik_logika import (
    awal_minggu,
    batas_utc,
    deteksi_pola_menurun,
    grafik_harian,
    grafik_mingguan,
    hitung_streak,
    mood_dominan,
    rata_harian,
    rata_periode,
    tanggal_lokal,
    tren,
)
from app.models import Mood, Pengguna, RiwayatMood, SumberMood, utcnow
from app.schemas import MoodOut


class MoodTidakDikenal(Exception): ...
class TitikTidakAda(Exception): ...


class PoinMoodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mood: MoodOut
    sumber: SumberMood
    catatan: str | None
    dicatat_pada: datetime  # UTC


class TitikGrafikOut(BaseModel):
    tanggal: date  # harian: tanggalnya; mingguan: hari Senin pekan itu
    rata_rata: float | None
    jumlah: int
    mood_dominan: str | None
    skor_min: int | None
    skor_maks: int | None


class GrafikOut(BaseModel):
    periode: Literal["harian", "mingguan"]
    utc_offset_jam: int
    dari: date
    sampai: date
    skala_min: int
    skala_maks: int
    titik: list[TitikGrafikOut]


class RingkasanOut(BaseModel):
    periode_hari: int
    jumlah_catatan: int
    hari_tercatat: int
    rata_rata: float | None
    rata_rata_sebelumnya: float | None
    tren: str | None  # "naik", "turun", "stabil", atau None bila data belum cukup
    mood_terbanyak: str | None
    streak_hari: int
    pola_menurun: bool
    alasan_pola: str | None


def cari_mood(db: Session, nama: str) -> Mood:
    mood = db.scalar(select(Mood).where(Mood.nama == nama.strip().lower()))
    if mood is None:
        raise MoodTidakDikenal()
    return mood


def catat_mood(db: Session, user: Pengguna, mood_nama: str, catatan: str | None) -> RiwayatMood:
    mood = cari_mood(db, mood_nama)
    titik = RiwayatMood(
        pengguna_id=user.id,
        mood_id=mood.id,
        sumber=SumberMood.manual,
        catatan=(catatan or "").strip() or None,
    )
    db.add(titik)
    db.commit()
    return titik


def daftar_riwayat(db: Session, user: Pengguna, dari: date | None, sampai: date | None,
                   limit: int, offset: int, offset_jam: int) -> list[RiwayatMood]:
    stmt = select(RiwayatMood).where(RiwayatMood.pengguna_id == user.id)
    if dari:
        stmt = stmt.where(RiwayatMood.dicatat_pada >= batas_utc(dari, offset_jam))
    if sampai:
        stmt = stmt.where(RiwayatMood.dicatat_pada < batas_utc(sampai + timedelta(days=1), offset_jam))
    stmt = stmt.order_by(RiwayatMood.dicatat_pada.desc(), RiwayatMood.id.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt))


def hapus_titik(db: Session, user: Pengguna, titik_id: int) -> None:
    titik = db.get(RiwayatMood, titik_id)
    if titik is None or titik.pengguna_id != user.id:
        raise TitikTidakAda()  # sengaja sama dengan "tidak ada" agar tidak membocorkan
    db.delete(titik)
    db.commit()


def _titik_mentah(db: Session, pengguna_id: int, dari: date, sampai: date, offset_jam: int):
    awal = batas_utc(dari, offset_jam)
    akhir = batas_utc(sampai + timedelta(days=1), offset_jam)
    baris = db.execute(
        select(RiwayatMood.dicatat_pada, Mood.skor, Mood.nama)
        .select_from(RiwayatMood)
        .join(Mood, Mood.id == RiwayatMood.mood_id)
        .where(
            RiwayatMood.pengguna_id == pengguna_id,
            RiwayatMood.dicatat_pada >= awal,
            RiwayatMood.dicatat_pada < akhir,
        )
        .order_by(RiwayatMood.dicatat_pada)
    ).all()
    return [(waktu, int(skor), nama) for waktu, skor, nama in baris]


def ambil_grafik(db: Session, user: Pengguna, periode: str, jumlah: int, offset_jam: int) -> GrafikOut:
    hari_ini = tanggal_lokal(utcnow(), offset_jam)
    if periode == "harian":
        dari = hari_ini - timedelta(days=jumlah - 1)
        titik = _titik_mentah(db, user.id, dari, hari_ini, offset_jam)
        hasil = grafik_harian(titik, dari, hari_ini, offset_jam)
    else:
        dari = awal_minggu(hari_ini) - timedelta(days=7 * (jumlah - 1))
        titik = _titik_mentah(db, user.id, dari, hari_ini, offset_jam)
        hasil = grafik_mingguan(titik, dari, hari_ini, offset_jam)
    skala = db.execute(select(func.min(Mood.skor), func.max(Mood.skor))).one()
    return GrafikOut(
        periode=periode,
        utc_offset_jam=offset_jam,
        dari=dari,
        sampai=hari_ini,
        skala_min=skala[0] or 1,
        skala_maks=skala[1] or 5,
        titik=[TitikGrafikOut(**asdict(h)) for h in hasil],
    )


def ambil_ringkasan(db: Session, user: Pengguna, hari: int, offset_jam: int) -> RingkasanOut:
    hari_ini = tanggal_lokal(utcnow(), offset_jam)
    panjang = max(2 * hari, 30)  # cukup untuk perbandingan dua periode dan runtutan hari
    titik = _titik_mentah(db, user.id, hari_ini - timedelta(days=panjang - 1), hari_ini, offset_jam)
    harian = rata_harian(titik, offset_jam)

    mulai_ini = hari_ini - timedelta(days=hari - 1)
    sampai_lalu = mulai_ini - timedelta(days=1)
    mulai_lalu = sampai_lalu - timedelta(days=hari - 1)
    rata_ini, hari_ada = rata_periode(harian, mulai_ini, hari_ini)
    rata_lalu, _ = rata_periode(harian, mulai_lalu, sampai_lalu)
    titik_periode = [t for t in titik if mulai_ini <= tanggal_lokal(t[0], offset_jam) <= hari_ini]
    pola, alasan = deteksi_pola_menurun(harian, hari_ini)

    return RingkasanOut(
        periode_hari=hari,
        jumlah_catatan=len(titik_periode),
        hari_tercatat=hari_ada,
        rata_rata=rata_ini,
        rata_rata_sebelumnya=rata_lalu,
        tren=tren(rata_ini, rata_lalu),
        mood_terbanyak=mood_dominan(titik_periode),
        streak_hari=hitung_streak(set(harian), hari_ini),
        pola_menurun=pola,
        alasan_pola=alasan,
    )