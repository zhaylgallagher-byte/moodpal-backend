"""Test pengujian scheduler notifikasi 3 waktu (Pagi 07:00, Siang 12:00, Malam 20:00)."""
from datetime import datetime, timedelta
from app.models import JenisNotifikasi, Mood, Notifikasi, Pengguna, RiwayatMood, Role, SumberMood, utcnow
from app.scheduler import job_checkin_siang, job_refleksi_dan_evaluasi_malam, job_sapaan_pagi


def test_tiga_notifikasi_harian(client, db):
    # Buat pengguna uji
    user = Pengguna(
        nama="Rina",
        email="rina_3waktu@contoh.com",
        password_hash="dummyhash",
        role=Role.user,
        aktif=True,
    )
    db.add(user)
    db.commit()

    # 1. Test Job Pagi (07:00)
    job_sapaan_pagi(db)
    notif_pagi = db.query(Notifikasi).filter(
        Notifikasi.pengguna_id == user.id,
        Notifikasi.judul.like("Selamat pagi%"),
    ).first()
    assert notif_pagi is not None
    assert "Rina" in notif_pagi.judul

    # 2. Test Job Siang (12:00)
    job_checkin_siang(db)
    notif_siang = db.query(Notifikasi).filter(
        Notifikasi.pengguna_id == user.id,
        Notifikasi.judul.like("Gimana harimu sejauh ini%"),
    ).first()
    assert notif_siang is not None
    assert "catat mood" in notif_siang.isi

    # 3. Test Job Malam (20:00) - Kondisi Normal (Refleksi)
    job_refleksi_dan_evaluasi_malam(db)
    notif_malam = db.query(Notifikasi).filter(
        Notifikasi.pengguna_id == user.id,
        Notifikasi.judul.like("Malam, Rina%"),
    ).first()
    assert notif_malam is not None
