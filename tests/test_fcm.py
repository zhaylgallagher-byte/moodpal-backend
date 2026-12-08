"""Test pengujian pengiriman notifikasi FCM (mode simulasi dan integrasi)."""
from unittest.mock import patch
from app.fcm_klien import apakah_firebase_aktif, kirim_fcm_banyak, kirim_fcm_pesan
from app.layanan_notifikasi import kirim_notifikasi_ke_pengguna
from app.models import JenisNotifikasi, PerangkatToken, StatusKirim


def test_fcm_mode_simulasi():
    # Tanpa file credentials, sistem harus otomatis masuk mode simulasi tanpa error
    sukses, msg_id = kirim_fcm_pesan("fcm_token_test_12345", "Judul", "Isi")
    assert sukses is True
    assert msg_id == "simulated-msg-id"

    sukses_cnt, gagal_cnt = kirim_fcm_banyak(["token_1", "token_2"], "Judul", "Isi")
    assert sukses_cnt == 2
    assert gagal_cnt == 0


def test_kirim_notifikasi_ke_pengguna(client, db):
    # Buat user baru
    r = client.post(
        "/auth/register",
        json={"nama": "FCM Tester", "email": "fcm_test@contoh.com", "password": "rahasia123", "hobi_ids": [1]},
    )
    user_id = r.json()["user"]["id"]

    # Simpan token perangkat untuk user
    token_obj = PerangkatToken(
        pengguna_id=user_id,
        token="token_device_fcm_123456",
        platform="android",
    )
    db.add(token_obj)
    db.commit()

    # Kirim notifikasi lewat layanan
    notif = kirim_notifikasi_ke_pengguna(
        db=db,
        pengguna_id=user_id,
        judul="Semangat Pagi!",
        isi="Jangan lupa cek mood kamu hari ini.",
        jenis=JenisNotifikasi.harian,
    )

    assert notif.id is not None
    assert notif.judul == "Semangat Pagi!"
    assert notif.status_kirim == StatusKirim.terkirim
    assert notif.dikirim_pada is not None
