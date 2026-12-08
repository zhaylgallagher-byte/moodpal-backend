"""Alur satu giliran curhat: deteksi krisis dan mood -> balasan -> simpan."""
import logging
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.chat import klien, persona
from app.config import get_settings
from app.models import Curhatan, Mood, Pengguna, Rekomendasi, RiwayatMood, SumberMood
from app.models_krisis import KejadianKrisis
from app.nlp.krisis import terindikasi_krisis
from app.nlp.predict import ModelBelumAda, deteksi

log = logging.getLogger(__name__)


class SesiTidakDitemukan(Exception):
    pass


@dataclass
class HasilCurhat:
    sesi_id: str
    balasan: str
    mode: str  # "llm" atau "template"
    mood: Mood | None
    yakin: bool
    risiko_krisis: bool
    bantuan: dict | None
    tawarkan_rekomendasi: bool


def _riwayat(db: Session, pengguna_id: int, sesi_id: str) -> tuple[list[dict], int]:
    maks = get_settings().chat_riwayat_maks
    kondisi = (Curhatan.pengguna_id == pengguna_id, Curhatan.sesi_id == sesi_id)
    baris = list(db.scalars(select(Curhatan).where(*kondisi).order_by(Curhatan.id.desc()).limit(maks)))
    baris.reverse()
    total = db.scalar(select(func.count()).select_from(Curhatan).where(*kondisi)) or 0
    pesan: list[dict] = []
    for b in baris:
        pesan.append({"role": "user", "content": b.teks})
        if b.balasan_bot:
            pesan.append({"role": "assistant", "content": b.balasan_bot})
    return pesan, total


def _cadangan(krisis: bool, mood: str | None, teks: str = "", riwayat: list[dict] | None = None) -> str:
    return persona.PESAN_KRISIS_TETAP if krisis else persona.balasan_template(mood, teks, riwayat)


def proses_curhat(db: Session, user: Pengguna, teks: str, sesi_id: str | None = None) -> HasilCurhat:
    teks = teks.strip()
    if sesi_id:
        pemilik = db.scalar(select(Curhatan.pengguna_id).where(Curhatan.sesi_id == sesi_id).limit(1))
        if pemilik is not None and pemilik != user.id:
            raise SesiTidakDitemukan()  # sengaja sama dengan "tidak ada", agar tidak membocorkan
    else:
        sesi_id = str(uuid4())

    # Jaring pengaman tidak bergantung pada model mood.
    krisis = terindikasi_krisis(teks)
    try:
        d = deteksi(teks)
    except (ModelBelumAda, ValueError):
        d = None
    yakin = bool(d and d.yakin and not krisis)
    nama_mood = d.mood if yakin else None

    pesan, sebelumnya = _riwayat(db, user.id, sesi_id)
    pesan.append({"role": "user", "content": teks})

    if krisis:
        system = persona.PROMPT_KRISIS
    else:
        system = persona.susun_prompt_dasar([h.nama for h in user.hobi], nama_mood)

    try:
        balasan, mode = klien.minta_balasan(system, pesan), "llm"
    except klien.KlienTidakTersedia:
        balasan, mode = _cadangan(krisis, nama_mood, teks, pesan), "template"
    except Exception:
        log.exception("Gagal memanggil model chat, memakai balasan cadangan")
        balasan, mode = _cadangan(krisis, nama_mood, teks, pesan), "template"

    # Mood hanya dicatat kalau model yakin dan tidak ada tanda krisis, supaya grafik tidak tercemar tebakan asal.
    mood_obj = db.scalar(select(Mood).where(Mood.nama == nama_mood)) if nama_mood else None
    curhatan = Curhatan(
        pengguna_id=user.id,
        sesi_id=sesi_id,
        teks=teks,
        balasan_bot=balasan,
        mood_id=mood_obj.id if mood_obj else None,
    )
    db.add(curhatan)
    db.flush()
    if mood_obj:
        db.add(
            RiwayatMood(
                pengguna_id=user.id, mood_id=mood_obj.id, sumber=SumberMood.curhat, curhatan_id=curhatan.id
            )
        )
    if krisis:
        db.add(KejadianKrisis(pengguna_id=user.id, curhatan_id=curhatan.id))
    db.commit()

    return HasilCurhat(
        sesi_id=sesi_id,
        balasan=balasan,
        mode=mode,
        mood=mood_obj,
        yakin=yakin,
        risiko_krisis=krisis,
        bantuan=persona.BANTUAN_KRISIS if krisis else None,
        tawarkan_rekomendasi=(not krisis) and (sebelumnya + 1 >= 2),
    )


def hapus_sesi(db: Session, user: Pengguna, sesi_id: str) -> bool:
    """Hapus satu percakapan milik pengguna. Titik mood di grafik tetap ada, hanya tautannya dilepas."""
    ids = list(
        db.scalars(select(Curhatan.id).where(Curhatan.pengguna_id == user.id, Curhatan.sesi_id == sesi_id))
    )
    if not ids:
        return False
    db.execute(update(RiwayatMood).where(RiwayatMood.curhatan_id.in_(ids)).values(curhatan_id=None))
    db.execute(update(Rekomendasi).where(Rekomendasi.curhatan_id.in_(ids)).values(curhatan_id=None))
    db.execute(delete(KejadianKrisis).where(KejadianKrisis.curhatan_id.in_(ids)))
    db.execute(delete(Curhatan).where(Curhatan.id.in_(ids)))
    db.commit()
    return True