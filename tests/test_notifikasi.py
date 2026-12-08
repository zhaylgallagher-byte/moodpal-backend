"""Test untuk fitur notifikasi dan manajemen token perangkat (UC009)."""
from sqlalchemy import select
from app.models import JenisNotifikasi, Notifikasi, PerangkatToken, StatusKirim


def _daftar(client, email="user_notif@contoh.com"):
    r = client.post(
        "/auth/register",
        json={"nama": "User Notif", "email": email, "password": "rahasia123", "hobi_ids": [1]},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_notifikasi_butuh_login(client):
    assert client.get("/notifikasi").status_code == 401
    assert client.post("/notifikasi/token", json={"token": "dummy_token"}).status_code == 401


def test_daftar_dan_update_token(client):
    headers = _daftar(client, "token_user@contoh.com")

    # 1. Simpan token baru
    res = client.post(
        "/notifikasi/token",
        json={"token": "fcm_dummy_token_1234567890", "platform": "android"},
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["token"] == "fcm_dummy_token_1234567890"
    assert data["platform"] == "android"

    # 2. Update token yang sama (misal platform berubah atau refresh)
    res2 = client.post(
        "/notifikasi/token",
        json={"token": "fcm_dummy_token_1234567890", "platform": "ios"},
        headers=headers,
    )
    assert res2.status_code == 200
    assert res2.json()["platform"] == "ios"


def test_hapus_token_perangkat(client):
    headers = _daftar(client, "hapus_token@contoh.com")
    token_str = "fcm_token_to_delete_1234567890"

    client.post(
        "/notifikasi/token",
        json={"token": token_str, "platform": "android"},
        headers=headers,
    )

    # Hapus token
    res = client.request(
        "DELETE",
        "/notifikasi/token",
        json={"token": token_str},
        headers=headers,
    )
    assert res.status_code == 204

    # Hapus lagi harus 404
    res_ulang = client.request(
        "DELETE",
        "/notifikasi/token",
        json={"token": token_str},
        headers=headers,
    )
    assert res_ulang.status_code == 404


def test_daftar_dan_baca_notifikasi(client):
    headers = _daftar(client, "baca_notif@contoh.com")

    # Ambil user_id dari me
    me = client.get("/auth/me", headers=headers).json()
    user_id = me["id"]

    # Tambahkan notifikasi lewat session test
    with client.Session() as s:
        notif1 = Notifikasi(
            pengguna_id=user_id,
            jenis=JenisNotifikasi.harian,
            judul="Halo MoodPal!",
            isi="Bagaimana kabarmu hari ini?",
            status_kirim=StatusKirim.terkirim,
            sudah_dibaca=False,
        )
        notif2 = Notifikasi(
            pengguna_id=user_id,
            jenis=JenisNotifikasi.perhatian,
            judul="Perhatian",
            isi="Mood kamu sedang menurun, istirahat yuk.",
            status_kirim=StatusKirim.terkirim,
            sudah_dibaca=False,
        )
        s.add_all([notif1, notif2])
        s.commit()
        notif1_id = notif1.id

    # 1. Get notifikasi
    res = client.get("/notifikasi", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    assert data["total_belum_dibaca"] == 2
    items = data["items"]
    assert any(n["judul"] == "Halo MoodPal!" for n in items)

    # 2. Baca satu notifikasi
    res_baca = client.put(f"/notifikasi/{notif1_id}/baca", headers=headers)
    assert res_baca.status_code == 200
    assert res_baca.json()["sudah_dibaca"] is True

    # 3. Baca semua notifikasi
    res_semua = client.put("/notifikasi/baca-semua", headers=headers)
    assert res_semua.status_code == 200

    # 4. Cek lagi, belum_dibaca harus 0
    res_check = client.get("/notifikasi?hanya_belum_dibaca=true", headers=headers)
    assert res_check.status_code == 200
    assert len(res_check.json()["items"]) == 0
