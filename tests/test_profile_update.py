"""Test pengujian fitur update profil, ganti password, dan upload foto profil."""
import io


def test_update_nama_profil(client, auth_headers):
    # Ubah nama
    res = client.put(
        "/auth/me",
        json={"nama": "Nama Baru Saya"},
        headers=auth_headers,
    )
    assert res.status_code == 200
    assert res.json()["nama"] == "Nama Baru Saya"

    # Validasi nama pendek gagal
    res_fail = client.put(
        "/auth/me",
        json={"nama": "a"},
        headers=auth_headers,
    )
    assert res_fail.status_code == 422


def test_ganti_password_profil(client, auth_headers):
    # Ganti password salah password lama
    res_fail = client.put(
        "/auth/me/password",
        json={"password_lama": "passwordsalah", "password_baru": "passwordbaru123"},
        headers=auth_headers,
    )
    assert res_fail.status_code == 400

    # Ganti password benar (password default register test: 'rahasia123')
    res_ok = client.put(
        "/auth/me/password",
        json={"password_lama": "rahasia123", "password_baru": "passwordbaru123"},
        headers=auth_headers,
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["status"] == "ok"


def test_upload_foto_profil(client, auth_headers):
    # PNG asli 1x1 piksel (bukan teks biasa), supaya lolos pengecekan jenis file
    png_1x1 = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108"
        "0600000031e9240500000011494441547801010a00f5ff0001"
        "00000000ffff030001010067c45e8e0000000049454e44ae426082"
    )
    file_dummy = io.BytesIO(png_1x1)
    file_dummy.name = "avatar.png"

    res = client.post(
        "/auth/me/foto",
        files={"foto": ("avatar.png", file_dummy, "image/png")},
        headers=auth_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["foto_profil"] is not None
    assert data["foto_profil"].startswith("/static/profil/")
    assert data["foto_profil"].endswith(".png")