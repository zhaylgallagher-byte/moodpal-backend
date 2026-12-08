DATA = {"nama": "Sari", "email": "Sari@Contoh.com", "password": "rahasia123", "hobi_ids": [1, 4]}


def daftar(client, **ubah):
    return client.post("/auth/register", json={**DATA, **ubah})


def test_register_berhasil_dan_langsung_dapat_token(client):
    r = daftar(client)
    assert r.status_code == 201
    body = r.json()
    assert body["access_token"]
    assert body["user"]["email"] == "sari@contoh.com"  # dinormalisasi ke huruf kecil
    assert body["user"]["role"] == "user"
    assert {h["id"] for h in body["user"]["hobi"]} == {1, 4}


def test_register_email_kembar_ditolak(client):
    assert daftar(client).status_code == 201
    assert daftar(client, email="sari@contoh.com").status_code == 409


def test_register_kata_sandi_pendek_ditolak(client):
    assert daftar(client, password="abc").status_code == 422


def test_register_hobi_tidak_valid_ditolak(client):
    assert daftar(client, hobi_ids=[1, 999]).status_code == 422


def test_register_tanpa_hobi_boleh(client):
    r = daftar(client, hobi_ids=[])
    assert r.status_code == 201
    assert r.json()["user"]["hobi"] == []


def test_login_berhasil(client):
    daftar(client)
    r = client.post("/auth/login", json={"email": "sari@contoh.com", "password": "rahasia123"})
    assert r.status_code == 200
    assert r.json()["access_token"]


def test_login_salah_sandi_dan_email_tak_dikenal_pesannya_sama(client):
    daftar(client)
    a = client.post("/auth/login", json={"email": "sari@contoh.com", "password": "salah-salah"})
    b = client.post("/auth/login", json={"email": "tidak@ada.com", "password": "salah-salah"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_me_butuh_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer ngawur"}).status_code == 401


def test_me_dengan_token(client):
    token = daftar(client).json()["access_token"]
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["nama"] == "Sari"