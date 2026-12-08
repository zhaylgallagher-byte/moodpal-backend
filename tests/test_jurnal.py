from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.models import RiwayatMood
from app.models_krisis import KejadianKrisis


def _daftar(client, email="sari@contoh.com"):
    r = client.post(
        "/auth/register",
        json={"nama": "Sari", "email": email, "password": "rahasia123", "hobi_ids": [4]},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _hari_ini_wita():
    return (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=8)).date()


def test_jurnal_butuh_login(client):
    assert client.post("/jurnal", json={"isi": "halo"}).status_code == 401
    assert client.get("/jurnal").status_code == 401


def test_buat_jurnal_tanpa_mood_tidak_membuat_titik(client):
    h = _daftar(client)
    r = client.post("/jurnal", json={"judul": "Hari ini", "isi": "Kuliah dari pagi."}, headers=h)
    assert r.status_code == 201
    b = r.json()
    assert b["mood"] is None and b["tanggal"] == _hari_ini_wita().isoformat()
    assert b["risiko_krisis"] is False and b["bantuan"] is None

    detail = client.get(f"/jurnal/{b['id']}", headers=h).json()
    assert detail["isi"] == "Kuliah dari pagi."
    assert client.get("/riwayat-mood", headers=h).json() == []


def test_jurnal_dengan_mood_ikut_menjadi_titik_riwayat(client):
    h = _daftar(client)
    r = client.post("/jurnal", json={"isi": "Presentasiku lancar.", "mood": "senang"}, headers=h)
    assert r.status_code == 201 and r.json()["mood"]["nama"] == "senang"
    titik = client.get("/riwayat-mood", headers=h).json()
    assert len(titik) == 1 and titik[0]["sumber"] == "jurnal" and titik[0]["mood"]["nama"] == "senang"


def test_ubah_jurnal_menyelaraskan_titik_mood(client):
    h = _daftar(client)
    j = client.post("/jurnal", json={"isi": "Hari ini oke.", "mood": "senang"}, headers=h).json()

    r = client.put(f"/jurnal/{j['id']}", json={"isi": "Ternyata berat.", "mood": "sedih"}, headers=h)
    assert r.status_code == 200
    assert r.json()["mood"]["nama"] == "sedih" and r.json()["isi"] == "Ternyata berat."
    titik = client.get("/riwayat-mood", headers=h).json()
    assert len(titik) == 1 and titik[0]["mood"]["nama"] == "sedih"

    r = client.put(f"/jurnal/{j['id']}", json={"isi": "Ternyata berat.", "mood": None}, headers=h)
    assert r.json()["mood"] is None
    assert client.get("/riwayat-mood", headers=h).json() == []


def test_hapus_jurnal_menyisakan_titik_mood(client):
    h = _daftar(client)
    j = client.post("/jurnal", json={"isi": "Deg-degan.", "mood": "cemas"}, headers=h).json()
    assert client.delete(f"/jurnal/{j['id']}", headers=h).status_code == 204
    assert client.get(f"/jurnal/{j['id']}", headers=h).status_code == 404
    assert len(client.get("/riwayat-mood", headers=h).json()) == 1
    with client.Session() as db:
        assert db.execute(select(RiwayatMood.jurnal_id)).all() == [(None,)]


def test_tanggal_jurnal_di_masa_depan_ditolak(client):
    h = _daftar(client)
    lusa = (_hari_ini_wita() + timedelta(days=2)).isoformat()
    assert client.post("/jurnal", json={"isi": "Nanti.", "tanggal": lusa}, headers=h).status_code == 422


def test_jurnal_berisi_tanda_krisis_menampilkan_bantuan_tanpa_dicatat(client):
    h = _daftar(client)
    biasa = client.post("/jurnal", json={"isi": "Capek tapi lega."}, headers=h).json()
    assert biasa["risiko_krisis"] is False

    berat = client.post("/jurnal", json={"isi": "Rasanya pengen mati aja."}, headers=h).json()
    assert berat["risiko_krisis"] is True
    assert any("119" in layanan["telepon"] for layanan in berat["bantuan"]["layanan"])
    with client.Session() as db:
        assert db.scalar(select(func.count()).select_from(KejadianKrisis)) == 0  # jurnal tidak dicatat sebagai kejadian


def test_jurnal_orang_lain_tidak_bisa_diakses(client):
    a = _daftar(client, "a@contoh.com")
    b = _daftar(client, "b@contoh.com")
    jid = client.post("/jurnal", json={"isi": "Rahasiaku."}, headers=a).json()["id"]
    assert client.get(f"/jurnal/{jid}", headers=b).status_code == 404
    assert client.put(f"/jurnal/{jid}", json={"isi": "diubah"}, headers=b).status_code == 404
    assert client.delete(f"/jurnal/{jid}", headers=b).status_code == 404
    assert client.get("/jurnal", headers=b).json()["total"] == 0


def test_daftar_jurnal_urut_terbaru_dengan_filter_dan_halaman(client):
    h = _daftar(client)
    hari_ini = _hari_ini_wita()
    for selisih in (2, 1, 0):
        tanggal = (hari_ini - timedelta(days=selisih)).isoformat()
        client.post("/jurnal", json={"isi": f"Catatan {selisih} hari lalu.", "tanggal": tanggal}, headers=h)

    semua = client.get("/jurnal", headers=h).json()
    assert semua["total"] == 3
    assert [x["tanggal"] for x in semua["items"]] == sorted((x["tanggal"] for x in semua["items"]), reverse=True)
    assert semua["items"][0]["cuplikan"].startswith("Catatan 0")

    sejak_kemarin = client.get(f"/jurnal?dari={(hari_ini - timedelta(days=1)).isoformat()}", headers=h).json()
    assert sejak_kemarin["total"] == 2
    halaman = client.get("/jurnal?limit=1&offset=1", headers=h).json()
    assert halaman["total"] == 3 and len(halaman["items"]) == 1


def test_isi_jurnal_kosong_ditolak(client):
    h = _daftar(client)
    assert client.post("/jurnal", json={"isi": "   "}, headers=h).status_code == 422