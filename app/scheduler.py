"""Scheduler otomatis untuk pengiriman notifikasi harian dan evaluasi pola mood (UC009).

Menjadwalkan 3 background task harian (jam bisa diatur lewat .env):
1. Pagi: sapaan ringan membuka hari.
2. Siang: ajakan singkat check-in suasana hati.
3. Malam: refleksi, plus pengecekan pola mood menurun.

PENTING soal privasi: isi notifikasi TIDAK PERNAH menyebutkan kondisi emosi
pengguna secara spesifik (misalnya "suasana hatimu berat"), karena notifikasi
bisa tampil di layar kunci dan dilihat orang lain di sekitar pengguna. Detail
lengkap hanya muncul setelah pengguna membuka aplikasi.
"""
import logging
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.grafik_logika import deteksi_pola_menurun, rata_harian, tanggal_lokal
from app.layanan_notifikasi import kirim_notifikasi_ke_pengguna
from app.models import JenisNotifikasi, Mood, Pengguna, RiwayatMood, Role, utcnow

log = logging.getLogger(__name__)
_scheduler = None

HARI_DATA_EVALUASI = 14  # cukup untuk deteksi_pola_menurun (butuh maks. 14 hari ke belakang)


def _pengguna_aktif(db: Session) -> list[Pengguna]:
    """Hanya pengguna yang masih aktif, role biasa, dan belum mematikan notifikasi."""
    return list(
        db.scalars(
            select(Pengguna).where(
                Pengguna.aktif == True,  # noqa: E712
                Pengguna.role == Role.user,
                Pengguna.notifikasi_aktif == True,  # noqa: E712
            )
        )
    )


def kirim_notifikasi_massal(
    judul_template: str,
    pesan_template: str,
    jenis: JenisNotifikasi = JenisNotifikasi.harian,
    db_session: Session | None = None,
):
    """Helper untuk mengirim notifikasi terjadwal ke semua pengguna yang mengizinkan."""
    db: Session = db_session if db_session is not None else SessionLocal()
    harus_tutup = db_session is None
    try:
        pengguna_list = _pengguna_aktif(db)
        total = len(pengguna_list)
        terkirim = 0

        for user in pengguna_list:
            try:
                judul = judul_template.format(nama=user.nama)
                pesan = pesan_template.format(nama=user.nama)
                kirim_notifikasi_ke_pengguna(
                    db=db,
                    pengguna_id=user.id,
                    judul=judul,
                    isi=pesan,
                    jenis=jenis,
                    lewati_jika_nonaktif=False,  # sudah difilter di _pengguna_aktif
                )
                terkirim += 1
            except Exception as e:
                log.error("Gagal mengirim notifikasi scheduler ke user_id %d: %s", user.id, e)

        log.info("[SCHEDULER] Selesai kirim massal: %d/%d terkirim.", terkirim, total)
    finally:
        if harus_tutup:
            db.close()


def job_sapaan_pagi(db_session: Session | None = None):
    """Sapaan pagi, ringan, tanpa menyinggung kondisi emosi apa pun."""
    log.info("[SCHEDULER] Memulai job sapaan pagi...")
    kirim_notifikasi_massal(
        judul_template="Selamat pagi, {nama} ☀️",
        pesan_template="Semoga harimu berjalan baik. MoodPal siap menemani kalau kamu butuh cerita.",
        db_session=db_session,
    )


def job_checkin_siang(db_session: Session | None = None):
    """Ajakan check-in siang, netral untuk semua kondisi."""
    log.info("[SCHEDULER] Memulai job check-in siang...")
    kirim_notifikasi_massal(
        judul_template="Gimana harimu sejauh ini, {nama}?",
        pesan_template="Luangkan sebentar untuk catat mood atau cerita di MoodPal, kalau sempat.",
        db_session=db_session,
    )


def job_refleksi_dan_evaluasi_malam(db_session: Session | None = None):
    """Refleksi malam, plus evaluasi pola mood menurun tanpa membocorkan detail di notifikasi."""
    log.info("[SCHEDULER] Memulai job refleksi dan evaluasi malam...")
    db: Session = db_session if db_session is not None else SessionLocal()
    harus_tutup = db_session is None
    try:
        pengguna_list = _pengguna_aktif(db)
        offset_jam = 8  # WITA; TODO: pakai zona waktu per pengguna kalau sudah disimpan
        hari_ini = tanggal_lokal(utcnow(), offset_jam)
        batas_mulai = utcnow() - timedelta(days=HARI_DATA_EVALUASI)

        for user in pengguna_list:
            titik_raw = list(
                db.execute(
                    select(RiwayatMood.dicatat_pada, Mood.skor, Mood.nama)
                    .join(Mood, RiwayatMood.mood_id == Mood.id)
                    .where(
                        RiwayatMood.pengguna_id == user.id,
                        RiwayatMood.dicatat_pada >= batas_mulai,
                    )
                    .order_by(RiwayatMood.dicatat_pada.asc())
                )
            )

            menurun = False
            if titik_raw:
                titik = [(waktu, skor, nama) for waktu, skor, nama in titik_raw]
                harian = rata_harian(titik, offset_jam)
                menurun, alasan = deteksi_pola_menurun(harian, hari_ini)
                if menurun:
                    # Alasan detailnya HANYA dicatat di log server, TIDAK dikirim ke HP pengguna.
                    log.info("Pola menurun terdeteksi pada user_id %d: %s", user.id, alasan)

            try:
                if menurun:
                    # Netral di luar: baru terasa personal setelah dibuka di aplikasi.
                    kirim_notifikasi_ke_pengguna(
                        db=db,
                        pengguna_id=user.id,
                        judul="MoodPal 💙",
                        isi="Ada yang ingin kamu ceritakan malam ini? Aku di sini kalau kamu butuh teman bicara.",
                        jenis=JenisNotifikasi.perhatian,
                        lewati_jika_nonaktif=False,
                    )
                else:
                    kirim_notifikasi_ke_pengguna(
                        db=db,
                        pengguna_id=user.id,
                        judul=f"Malam, {user.nama} 🌙",
                        isi="Sebelum tidur, mau tulis sedikit refleksi hari ini di MoodPal?",
                        jenis=JenisNotifikasi.harian,
                        lewati_jika_nonaktif=False,
                    )
            except Exception as e:
                log.error("Gagal kirim notif malam ke user_id %d: %s", user.id, e)

        log.info("[SCHEDULER] Selesai job refleksi & evaluasi malam.")
    finally:
        if harus_tutup:
            db.close()


def mulai_scheduler():
    """Menjalankan background scheduler APScheduler dengan 3 jadwal (bisa diatur lewat .env)."""
    global _scheduler
    s = get_settings()

    if not s.scheduler_aktif:
        log.info("[SCHEDULER] Scheduler dinonaktifkan di konfigurasi.")
        return None

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger

        if _scheduler is not None and _scheduler.running:
            return _scheduler

        _scheduler = BackgroundScheduler(timezone="Asia/Makassar")  # WITA (UTC+8)

        _scheduler.add_job(
            job_sapaan_pagi,
            trigger=CronTrigger(
                hour=s.jam_notifikasi_pagi, minute=s.menit_notifikasi_pagi, timezone="Asia/Makassar"
            ),
            id="job_sapaan_pagi",
            name="Sapaan Pagi",
            replace_existing=True,
        )
        _scheduler.add_job(
            job_checkin_siang,
            trigger=CronTrigger(
                hour=s.jam_notifikasi_siang, minute=s.menit_notifikasi_siang, timezone="Asia/Makassar"
            ),
            id="job_checkin_siang",
            name="Check-in Siang",
            replace_existing=True,
        )
        _scheduler.add_job(
            job_refleksi_dan_evaluasi_malam,
            trigger=CronTrigger(
                hour=s.jam_notifikasi_malam, minute=s.menit_notifikasi_malam, timezone="Asia/Makassar"
            ),
            id="job_refleksi_malam",
            name="Refleksi & Evaluasi Malam",
            replace_existing=True,
        )

        _scheduler.start()
        log.info(
            "[SCHEDULER] Berhasil aktif: Pagi (%02d:%02d), Siang (%02d:%02d), Malam (%02d:%02d) WITA",
            s.jam_notifikasi_pagi, s.menit_notifikasi_pagi,
            s.jam_notifikasi_siang, s.menit_notifikasi_siang,
            s.jam_notifikasi_malam, s.menit_notifikasi_malam,
        )
        return _scheduler
    except Exception as e:
        log.warning("[SCHEDULER] Gagal mengaktifkan APScheduler: %s. Background job dinonaktifkan.", e)
        return None


def hentikan_scheduler():
    """Menghentikan scheduler saat aplikasi shutdown."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        log.info("[SCHEDULER] Background scheduler dimatikan.")
        _scheduler = None