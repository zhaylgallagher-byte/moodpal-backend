"""Rekomendasi aktivitas: satu kartu per hobi yang cocok dengan mood, plus ide hobi lain."""
import random
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Aktivitas, Curhatan, Feedback, Hobi, Mood, Pengguna, Rekomendasi, utcnow
from app.models_krisis import KejadianKrisis
from app.rekom_logika import hitung_bobot, pilih_berbobot, ringkas_feedback, urut_hobi
from app.schemas import MoodOut

MAKS_KARTU = 5               # paling banyak kartu dari hobi pengguna
JUMLAH_COBA = 3              # kartu "coba hal lain"
JUMLAH_COBA_TANPA_HOBI = 5   # kalau pengguna belum punya hobi
JENDELA_BARU = timedelta(hours=24)


# --- kesalahan yang dipetakan router ke kode HTTP ------------------------------
class SesiTidakAda(Exception): ...
class PercakapanSedangBerat(Exception): ...
class MoodTidakDikenal(Exception): ...
class MoodBelumTerdeteksi(Exception): ...
class RekomendasiTidakAda(Exception): ...
class TidakAdaSaranLain(Exception): ...


# --- bentuk keluaran -----------------------------------------------------------
class AktivitasKartu(BaseModel):
    id: int
    judul: str
    deskripsi: str | None


class HobiKartu(BaseModel):
    id: int
    nama: str


class KartuOut(BaseModel):
    rekomendasi_id: int
    aktivitas: AktivitasKartu
    hobi: HobiKartu
    jenis: Literal["sesuai_hobi", "coba_hal_lain"]
    alasan: str
    dipilih: bool
    umpan_balik: bool | None  # True = membantu, False = tidak, None = belum dinilai


class RekomendasiOut(BaseModel):
    mood: MoodOut
    kartu: list[KartuOut]
    coba_lainnya: list[KartuOut]
    pesan: str | None = None


def _alasan(jenis: str, hobi_nama: str, mood_nama: str) -> str:
    if jenis == "sesuai_hobi":
        return f"Cocok saat kamu merasa {mood_nama}, dan kamu suka {hobi_nama.lower()}."
    return f"Mungkin menarik dicoba ({hobi_nama.lower()}). Cocok saat kamu merasa {mood_nama}."


def _kartu(rek: Rekomendasi, akt: Aktivitas, hobi_nama: str, mood_nama: str, jenis: str,
           umpan: bool | None = None) -> KartuOut:
    return KartuOut(
        rekomendasi_id=rek.id,
        aktivitas=AktivitasKartu(id=akt.id, judul=akt.judul, deskripsi=akt.deskripsi),
        hobi=HobiKartu(id=akt.hobi_id, nama=hobi_nama),
        jenis=jenis,
        alasan=_alasan(jenis, hobi_nama, mood_nama),
        dipilih=rek.dipilih,
        umpan_balik=umpan,
    )


def _kartu_dari_rek(rek: Rekomendasi, hobi_user_ids: set[int]) -> KartuOut:
    akt = rek.aktivitas
    jenis = "sesuai_hobi" if akt.hobi_id in hobi_user_ids else "coba_hal_lain"
    umpan = rek.feedback.membantu if rek.feedback else None
    return _kartu(rek, akt, akt.hobi.nama, rek.mood.nama, jenis, umpan)


# --- bahan pemilihan -----------------------------------------------------------
def _riwayat_feedback(db: Session, pengguna_id: int):
    baris = db.execute(
        select(Rekomendasi.aktivitas_id, Aktivitas.hobi_id, Feedback.membantu)
        .select_from(Rekomendasi)
        .join(Feedback, Feedback.rekomendasi_id == Rekomendasi.id)
        .join(Aktivitas, Aktivitas.id == Rekomendasi.aktivitas_id)
        .where(Rekomendasi.pengguna_id == pengguna_id)
        .order_by(Feedback.id)
    ).all()
    return ringkas_feedback([(a, h, bool(m)) for a, h, m in baris])


def _baru_dilihat(db: Session, pengguna_id: int) -> set[int]:
    batas = utcnow() - JENDELA_BARU
    return set(
        db.scalars(
            select(Rekomendasi.aktivitas_id).where(
                Rekomendasi.pengguna_id == pengguna_id, Rekomendasi.dibuat_pada >= batas
            )
        )
    )


def _kandidat(db: Session, mood_id: int, hobi_ids: list[int] | None = None) -> list[Aktivitas]:
    stmt = select(Aktivitas).where(Aktivitas.aktif.is_(True), Aktivitas.mood.any(Mood.id == mood_id))
    if hobi_ids is not None:
        stmt = stmt.where(Aktivitas.hobi_id.in_(hobi_ids))
    return list(db.scalars(stmt))


# --- menentukan mood -----------------------------------------------------------
def tentukan_mood(db: Session, user: Pengguna, mood_nama: str | None, sesi_id: str | None):
    """Mood dari nama yang dikirim, atau dari percakapan. Mengembalikan (Mood, curhatan_id)."""
    curhatan_id = None
    mood_sesi = None
    if sesi_id:
        kondisi = (Curhatan.pengguna_id == user.id, Curhatan.sesi_id == sesi_id)
        terakhir = list(db.scalars(select(Curhatan).where(*kondisi).order_by(Curhatan.id.desc()).limit(3)))
        if not terakhir:
            raise SesiTidakAda()
        # Jangan menyodorkan saran kegiatan saat percakapan baru saja memuat tanda krisis.
        krisis = db.scalar(
            select(KejadianKrisis.id).where(KejadianKrisis.curhatan_id.in_([c.id for c in terakhir])).limit(1)
        )
        if krisis is not None:
            raise PercakapanSedangBerat()
        curhatan_id = terakhir[0].id
        bermood = db.scalars(
            select(Curhatan).where(*kondisi, Curhatan.mood_id.is_not(None)).order_by(Curhatan.id.desc()).limit(1)
        ).first()
        mood_sesi = bermood.mood if bermood else None

    if mood_nama:
        mood = db.scalar(select(Mood).where(Mood.nama == mood_nama.strip().lower()))
        if mood is None:
            raise MoodTidakDikenal()
        return mood, curhatan_id
    if mood_sesi is None:
        raise MoodBelumTerdeteksi()
    return mood_sesi, curhatan_id


# --- membuat rekomendasi -------------------------------------------------------
def buat_rekomendasi(db: Session, user: Pengguna, mood: Mood, curhatan_id: int | None = None,
                     rng: random.Random | None = None) -> RekomendasiOut:
    rng = rng or random.Random()
    hobi_user = {h.id for h in user.hobi}
    disukai, ditolak, skor_hobi = _riwayat_feedback(db, user.id)
    baru = _baru_dilihat(db, user.id)
    hobi_nama = {h.id: h.nama for h in db.scalars(select(Hobi))}

    per_hobi: dict[int, list[Aktivitas]] = {}
    for a in _kandidat(db, mood.id):
        if a.id not in ditolak:
            per_hobi.setdefault(a.hobi_id, []).append(a)

    def pilih(hobi_id: int) -> Aktivitas:
        kandidat = per_hobi[hobi_id]
        bobot = [hitung_bobot(a.id in disukai, a.id in baru) for a in kandidat]
        return pilih_berbobot(kandidat, bobot, rng)

    urutan = urut_hobi({h: skor_hobi.get(h, 0) for h in hobi_user}, rng)[:MAKS_KARTU]
    terpilih = [(pilih(h), "sesuai_hobi") for h in urutan if h in per_hobi]

    lain = [h for h in per_hobi if h not in hobi_user]
    rng.shuffle(lain)
    jumlah = JUMLAH_COBA if hobi_user else JUMLAH_COBA_TANPA_HOBI
    terpilih += [(pilih(h), "coba_hal_lain") for h in lain[:jumlah]]

    baris = []
    for akt, jenis in terpilih:
        rek = Rekomendasi(pengguna_id=user.id, aktivitas_id=akt.id, mood_id=mood.id, curhatan_id=curhatan_id)
        db.add(rek)
        baris.append((rek, akt, jenis))
    db.flush()  # mengisi id tiap rekomendasi
    db.commit()

    kartu = [_kartu(r, a, hobi_nama[a.hobi_id], mood.nama, j) for r, a, j in baris]
    sesuai = [k for k in kartu if k.jenis == "sesuai_hobi"]
    coba = [k for k in kartu if k.jenis == "coba_hal_lain"]

    pesan = None
    if not hobi_user:
        pesan = "Kamu belum memilih hobi. Ini beberapa ide dari berbagai bidang; kalau ada yang cocok, tambahkan ke hobimu."
    elif not sesuai:
        pesan = "Belum ada saran dari hobimu yang cocok untuk perasaan ini. Coba ide-ide lain di bawah."
    return RekomendasiOut(mood=MoodOut.model_validate(mood), kartu=sesuai, coba_lainnya=coba, pesan=pesan)


# --- aksi pada satu kartu ------------------------------------------------------
def _milik(db: Session, user: Pengguna, rekomendasi_id: int) -> Rekomendasi:
    rek = db.get(Rekomendasi, rekomendasi_id)
    if rek is None or rek.pengguna_id != user.id:
        raise RekomendasiTidakAda()  # sengaja sama dengan "tidak ada" agar tidak membocorkan
    return rek


def ganti_saran(db: Session, user: Pengguna, rekomendasi_id: int, rng: random.Random | None = None) -> KartuOut:
    rng = rng or random.Random()
    rek = _milik(db, user, rekomendasi_id)
    akt_lama = rek.aktivitas
    disukai, ditolak, _ = _riwayat_feedback(db, user.id)
    baru = _baru_dilihat(db, user.id)

    kandidat = [
        a for a in _kandidat(db, rek.mood_id, [akt_lama.hobi_id]) if a.id != akt_lama.id and a.id not in ditolak
    ]
    pool = [a for a in kandidat if a.id not in baru] or kandidat
    if not pool:
        raise TidakAdaSaranLain()
    akt = pilih_berbobot(pool, [hitung_bobot(a.id in disukai, a.id in baru) for a in pool], rng)

    baru_rek = Rekomendasi(
        pengguna_id=user.id, aktivitas_id=akt.id, mood_id=rek.mood_id, curhatan_id=rek.curhatan_id
    )
    db.add(baru_rek)
    db.commit()
    return _kartu_dari_rek(baru_rek, {h.id for h in user.hobi})


def tandai_dipilih(db: Session, user: Pengguna, rekomendasi_id: int) -> KartuOut:
    rek = _milik(db, user, rekomendasi_id)
    rek.dipilih = True
    db.commit()
    return _kartu_dari_rek(rek, {h.id for h in user.hobi})


def beri_umpan_balik(db: Session, user: Pengguna, rekomendasi_id: int, membantu: bool) -> KartuOut:
    rek = _milik(db, user, rekomendasi_id)
    if rek.feedback is None:
        rek.feedback = Feedback(membantu=membantu)
    else:
        rek.feedback.membantu = membantu
    db.commit()
    return _kartu_dari_rek(rek, {h.id for h in user.hobi})


def tambah_hobi_dari(db: Session, user: Pengguna, rekomendasi_id: int) -> list[Hobi]:
    """Untuk kartu 'coba hal lain': jadikan hobi kartu itu sebagai hobi pengguna."""
    rek = _milik(db, user, rekomendasi_id)
    hobi = rek.aktivitas.hobi
    if hobi not in user.hobi:
        user.hobi.append(hobi)
        db.commit()
    return sorted(user.hobi, key=lambda h: h.id)


def riwayat(db: Session, user: Pengguna, batas: int = 20) -> list[KartuOut]:
    baris = db.scalars(
        select(Rekomendasi).where(Rekomendasi.pengguna_id == user.id).order_by(Rekomendasi.id.desc()).limit(batas)
    )
    hobi_user = {h.id for h in user.hobi}
    return [_kartu_dari_rek(r, hobi_user) for r in baris]