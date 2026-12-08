from sqlalchemy import select

from app.models import Hobi, Mood, Pengguna, Rekomendasi, Role
from app.security import hash_password


def header(token):
    return {"Authorization": f"Bearer {token}"}


def daftar_user(client, email="sari@contoh.com", hobi_ids=None):
    r = client.post(
        "/auth/register",
        json={"nama": "Sari", "email": email, "password": "rahasia123", "hobi_ids": hobi_ids or []},
    )
    assert r.status_code == 201
    return r.json()


def header_admin(client):
    with client.Session() as db:
        db.add(
            Pengguna(
                nama="Admin",
                email="admin@contoh.com",
                password_hash=hash_password("rahasia123"),
                role=Role.admin,
            )
        )
        db.commit()
    r = client.post("/auth/login", json={"email": "admin@contoh.com", "password": "rahasia123"})
    return header(r.json()["access_token"])


# --- publik & profil hobi ----------------------------------------------------
def test_daftar_hobi_publik(client):
    r = client.get("/hobi")
    assert r.status_code == 200
    assert len(r.json()) == 8


def test_daftar_mood(client):
    r = client.get("/mood")
    assert r.status_code == 200
    assert {m["nama"] for m in r.json()} == {"senang", "netral", "bingung", "lelah", "cemas", "sedih", "marah"}


def test_ganti_hobi_saya(client):
    token = daftar_user(client, hobi_ids=[1])["access_token"]
    r = client.put("/hobi/saya", json={"hobi_ids": [2, 3]}, headers=header(token))
    assert r.status_code == 200
    assert {h["id"] for h in r.json()} == {2, 3}
    r = client.get("/hobi/saya", headers=header(token))
    assert {h["id"] for h in r.json()} == {2, 3}


def test_hobi_saya_tidak_boleh_kosong(client):
    token = daftar_user(client)["access_token"]
    assert client.put("/hobi/saya", json={"hobi_ids": []}, headers=header(token)).status_code == 422


def test_hobi_saya_id_tidak_valid(client):
    token = daftar_user(client)["access_token"]
    assert client.put("/hobi/saya", json={"hobi_ids": [1, 999]}, headers=header(token)).status_code == 422


def test_hobi_saya_butuh_login(client):
    assert client.get("/hobi/saya").status_code == 401
    assert client.put("/hobi/saya", json={"hobi_ids": [1]}).status_code == 401


# --- hak akses admin ---------------------------------------------------------
def test_admin_butuh_token(client):
    assert client.get("/admin/aktivitas").status_code == 401


def test_user_biasa_dilarang_ke_admin(client):
    token = daftar_user(client)["access_token"]
    assert client.get("/admin/aktivitas", headers=header(token)).status_code == 403


# --- data awal ---------------------------------------------------------------
def test_setiap_hobi_punya_aktivitas_untuk_setiap_mood(client):
    with client.Session() as db:
        semua_mood = set(db.scalars(select(Mood.nama)))
        for hobi in db.scalars(select(Hobi)):
            tercakup = {m.nama for a in hobi.aktivitas for m in a.mood}
            assert tercakup == semua_mood, f"Hobi '{hobi.nama}' belum lengkap untuk semua mood"


# --- CRUD admin --------------------------------------------------------------
def test_admin_crud_aktivitas(client):
    h = header_admin(client)
    body = {"hobi_id": 1, "judul": "Baca novel baru", "deskripsi": "Coba satu bab", "aktif": True, "mood_ids": [1, 2]}

    r = client.post("/admin/aktivitas", json=body, headers=h)
    assert r.status_code == 201
    data = r.json()
    aid = data["id"]
    assert data["hobi"]["id"] == 1
    assert {m["id"] for m in data["mood"]} == {1, 2}

    assert client.post("/admin/aktivitas", json=body, headers=h).status_code == 409  # judul kembar

    r = client.put(
        f"/admin/aktivitas/{aid}",
        json={**body, "judul": "Baca novel lama", "aktif": False, "mood_ids": [3]},
        headers=h,
    )
    assert r.status_code == 200
    assert r.json()["aktif"] is False
    assert [m["id"] for m in r.json()["mood"]] == [3]

    r = client.get("/admin/aktivitas", params={"q": "novel lama"}, headers=h)
    assert r.json()["total"] == 1

    assert client.delete(f"/admin/aktivitas/{aid}", headers=h).status_code == 204
    assert client.get(f"/admin/aktivitas/{aid}", headers=h).status_code == 404


def test_hapus_aktivitas_yang_pernah_direkomendasikan_ditolak(client):
    h = header_admin(client)
    user = daftar_user(client)["user"]
    with client.Session() as db:
        db.add(Rekomendasi(pengguna_id=user["id"], aktivitas_id=1, mood_id=1))
        db.commit()
    assert client.delete("/admin/aktivitas/1", headers=h).status_code == 409


def test_hapus_hobi_yang_masih_dipakai_ditolak(client):
    h = header_admin(client)
    assert client.delete("/admin/hobi/1", headers=h).status_code == 409

    r = client.post("/admin/hobi", json={"nama": "Berkebun"}, headers=h)
    assert r.status_code == 201
    assert client.post("/admin/hobi", json={"nama": "berkebun"}, headers=h).status_code == 409
    assert client.delete(f"/admin/hobi/{r.json()['id']}", headers=h).status_code == 204


def test_admin_crud_mood(client):
    h = header_admin(client)
    r = client.post("/admin/mood", json={"nama": "Gembira", "skor": 5, "deskripsi": "x"}, headers=h)
    assert r.status_code == 201
    assert r.json()["nama"] == "gembira"  # disimpan huruf kecil
    mid = r.json()["id"]

    assert client.post("/admin/mood", json={"nama": "gembira", "skor": 5}, headers=h).status_code == 409
    assert client.post("/admin/mood", json={"nama": "aneh", "skor": 9}, headers=h).status_code == 422

    r = client.put(f"/admin/mood/{mid}", json={"nama": "gembira", "skor": 4}, headers=h)
    assert r.status_code == 200 and r.json()["skor"] == 4

    assert client.delete(f"/admin/mood/{mid}", headers=h).status_code == 204
    assert client.delete("/admin/mood/1", headers=h).status_code == 409  # masih dipakai aktivitas