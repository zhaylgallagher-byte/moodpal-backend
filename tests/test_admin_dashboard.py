"""Test pengujian endpoint dashboard admin web."""
from datetime import timedelta
from app.models import Curhatan, Feedback, Jurnal, Mood, Pengguna, Rekomendasi, RiwayatMood, Role, SumberMood, utcnow
from app.models_krisis import KejadianKrisis


def _login_admin(client):
    r = client.post(
        "/auth/login",
        json={"email": "admin@contoh.com", "password": "admin123password"},
    )
    if r.status_code == 200:
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return None


def test_dashboard_admin_hanya_bisa_diakses_admin(client):
    # Akses tanpa token
    assert client.get("/admin/dashboard").status_code == 401

    # Akses dengan user biasa
    r_user = client.post(
        "/auth/register",
        json={"nama": "User Biasa", "email": "biasa@contoh.com", "password": "rahasia123", "hobi_ids": [1]},
    )
    h_user = {"Authorization": f"Bearer {r_user.json()['access_token']}"}
    assert client.get("/admin/dashboard", headers=h_user).status_code == 403


def test_ringkasan_dashboard_berhasil(client, db):
    # Buat admin manual jika belum ada
    admin_user = Pengguna(
        nama="Admin MoodPal",
        email="superadmin@moodpal.com",
        password_hash="dummyhash",
        role=Role.admin,
        aktif=True,
    )
    db.add(admin_user)
    db.commit()

    # Login token admin
    from app.security import create_access_token
    token = create_access_token(admin_user.id)
    h_admin = {"Authorization": f"Bearer {token}"}

    # Ambil dashboard
    res = client.get("/admin/dashboard", headers=h_admin)
    assert res.status_code == 200
    data = res.json()

    assert "total_pengguna" in data
    assert "total_curhatan" in data
    assert "total_jurnal" in data
    assert "kejadian_krisis_7_hari" in data
    assert "sebaran_mood_30_hari" in data
    assert isinstance(data["sebaran_mood_30_hari"], list)
