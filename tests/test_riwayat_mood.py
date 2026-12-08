from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import Mood, RiwayatMood, SumberMood


def _daftar(client, email="sari@contoh.com"):
    r = client.post(
        "/auth/register",
        json={"nama": "Sari", "email": email, "password": "rahasia123", "hobi_ids": [4]},
    )
    b = r.json()
    return {"Authorization": f"Bearer {b['access_token']}"}, b["user"]["id"]


def _sekarang_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hari_ini_wita():
    return (_sekarang_utc() + timedelta(hours=8)).date()


def _catat(client, h, mood, catatan=None):
    return client.post("/riwayat-mood", json={"mood": mood, "catatan": catatan}, headers=h)


def test_riwayat_mood_butuh_login(client):
    assert client.post("/riwayat-mood", json={"mood": "senang"}).status_code == 401
    assert client.get("/riwayat-mood/grafik").status_code == 401
    assert client.get("/riwayat-mood/ringkasan").status_code == 401


def test_catat_mood_manual_lalu_muncul_di_riwayat(client):
    h, _ = _daftar(client)
    r = _catat(client, h, "Cemas", "deg-degan sebelum rapat")
    assert r.status_code == 201
    b = r.json()
    assert b["mood"]["nama"] == "cemas" and b["sumber"] == "manual"
    assert b["catatan"] == "deg-degan sebelum rapat" and b["risiko_krisis"] is False

    riwayat = client.get("/riwayat-mood", headers=h).json()
    assert len(riwayat) == 1 and riwayat[0]["id"] == b["id"]


def test_mood_tidak_dikenal_ditolak(client):
    h, _ = _daftar(client)
    assert _catat(client, h, "ngawur").status_code == 422


def test_catatan_berisi_tanda_krisis_menampilkan_bantuan(client):
    h, _ = _daftar(client)
    b = _catat(client, h, "sedih", "rasanya pengen mati aja").json()
    assert b["risiko_krisis"] is True
    assert any("119" in layanan["telepon"] for layanan in b["bantuan"]["layanan"])


def test_grafik_harian_mengisi_semua_hari(client):
    h, _ = _daftar(client)
    _catat(client, h, "senang")
    _catat(client, h, "sedih")
    r = client.get("/riwayat-mood/grafik?periode=harian&jumlah=7", headers=h)
    assert r.status_code == 200
    b = r.json()
    assert b["periode"] == "harian" and len(b["titik"]) == 7
    assert (b["skala_min"], b["skala_maks"]) == (1, 5)
    hari_ini = b["titik"][-1]
    assert hari_ini["tanggal"] == _hari_ini_wita().isoformat()
    assert hari_ini["jumlah"] == 2 and hari_ini["rata_rata"] == 3.0
    assert all(t["rata_rata"] is None for t in b["titik"][:-1])


def test_grafik_mingguan_per_senin(client):
    h, _ = _daftar(client)
    _catat(client, h, "senang")
    b = client.get("/riwayat-mood/grafik?periode=mingguan&jumlah=4", headers=h).json()
    assert len(b["titik"]) == 4
    assert all(datetime.fromisoformat(t["tanggal"]).weekday() == 0 for t in b["titik"])
    assert b["titik"][-1]["jumlah"] == 1
    assert client.get("/riwayat-mood/grafik?periode=mingguan&jumlah=30", headers=h).status_code == 422


def test_ringkasan_dasar(client):
    h, _ = _daftar(client)
    _catat(client, h, "senang")
    _catat(client, h, "sedih")
    b = client.get("/riwayat-mood/ringkasan?hari=7", headers=h).json()
    assert b["jumlah_catatan"] == 2 and b["hari_tercatat"] == 1 and b["streak_hari"] == 1
    assert b["rata_rata"] == 3.0 and b["mood_terbanyak"] == "sedih"  # seri: urut abjad
    assert b["rata_rata_sebelumnya"] is None and b["tren"] is None
    assert b["pola_menurun"] is False


def test_pola_menurun_terdeteksi_setelah_tiga_hari_berat(client):
    h, uid = _daftar(client)
    with client.Session() as db:
        sedih = db.scalar(select(Mood.id).where(Mood.nama == "sedih"))
        for i in range(3):
            db.add(
                RiwayatMood(
                    pengguna_id=uid,
                    mood_id=sedih,
                    sumber=SumberMood.manual,
                    dicatat_pada=_sekarang_utc() - timedelta(days=i),
                )
            )
        db.commit()
    b = client.get("/riwayat-mood/ringkasan", headers=h).json()
    assert b["pola_menurun"] is True and "tiga hari" in b["alasan_pola"]
    assert b["streak_hari"] == 3


def test_hapus_catatan_dan_catatan_orang_lain_tidak_bisa_dihapus(client):
    a, _ = _daftar(client, "a@contoh.com")
    b, _ = _daftar(client, "b@contoh.com")
    titik_id = _catat(client, a, "marah").json()["id"]
    assert client.delete(f"/riwayat-mood/{titik_id}", headers=b).status_code == 404
    assert client.delete(f"/riwayat-mood/{titik_id}", headers=a).status_code == 204
    assert client.get("/riwayat-mood", headers=a).json() == []


def test_filter_tanggal_riwayat(client):
    h, _ = _daftar(client)
    _catat(client, h, "senang")
    hari_ini = _hari_ini_wita()
    besok = (hari_ini + timedelta(days=1)).isoformat()
    assert len(client.get(f"/riwayat-mood?dari={hari_ini.isoformat()}", headers=h).json()) == 1
    assert client.get(f"/riwayat-mood?dari={besok}", headers=h).json() == []
    kemarin = (hari_ini - timedelta(days=1)).isoformat()
    assert client.get(f"/riwayat-mood?sampai={kemarin}", headers=h).json() == []