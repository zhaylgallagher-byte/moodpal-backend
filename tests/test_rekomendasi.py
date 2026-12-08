from sqlalchemy import select

from app.models import Curhatan, Mood, Rekomendasi
from app.models_krisis import KejadianKrisis


def _daftar(client, email="sari@contoh.com", hobi_ids=None):
    r = client.post(
        "/auth/register",
        json={"nama": "Sari", "email": email, "password": "rahasia123", "hobi_ids": hobi_ids or []},
    )
    b = r.json()
    return {"Authorization": f"Bearer {b['access_token']}"}, b["user"]["id"]


def _mood_id(db, nama):
    return db.scalar(select(Mood.id).where(Mood.nama == nama))


def test_rekomendasi_butuh_login(client):
    assert client.post("/rekomendasi", json={"mood": "cemas"}).status_code == 401


def test_harus_mengisi_mood_atau_sesi(client):
    h, _ = _daftar(client, hobi_ids=[4])
    assert client.post("/rekomendasi", json={}, headers=h).status_code == 422


def test_mood_tidak_dikenal_ditolak(client):
    h, _ = _daftar(client, hobi_ids=[4])
    assert client.post("/rekomendasi", json={"mood": "ngawur"}, headers=h).status_code == 422


def test_satu_kartu_per_hobi_dan_cocok_dengan_mood(client):
    h, _ = _daftar(client, hobi_ids=[1, 4, 5])
    r = client.post("/rekomendasi", json={"mood": "cemas"}, headers=h)
    assert r.status_code == 200
    b = r.json()
    assert b["mood"]["nama"] == "cemas"
    assert len(b["kartu"]) == 3
    assert {k["hobi"]["id"] for k in b["kartu"]} == {1, 4, 5}
    assert all(k["jenis"] == "sesuai_hobi" for k in b["kartu"])

    assert len(b["coba_lainnya"]) == 3
    assert not ({k["hobi"]["id"] for k in b["coba_lainnya"]} & {1, 4, 5})
    assert all(k["jenis"] == "coba_hal_lain" for k in b["coba_lainnya"])

    with client.Session() as db:
        semua = list(db.scalars(select(Rekomendasi)))
        assert len(semua) == 6
        for rek in semua:
            assert "cemas" in {m.nama for m in rek.aktivitas.mood}


def test_pengguna_tanpa_hobi_mendapat_ide_dari_berbagai_bidang(client):
    h, _ = _daftar(client)
    b = client.post("/rekomendasi", json={"mood": "sedih"}, headers=h).json()
    assert b["kartu"] == []
    assert len(b["coba_lainnya"]) == 5
    assert "belum memilih hobi" in b["pesan"]


def test_kartu_dari_hobi_pengguna_paling_banyak_lima(client):
    h, _ = _daftar(client, hobi_ids=list(range(1, 9)))
    b = client.post("/rekomendasi", json={"mood": "lelah"}, headers=h).json()
    assert len(b["kartu"]) == 5
    assert b["coba_lainnya"] == []


def test_ganti_saran_memberi_aktivitas_lain_dari_hobi_yang_sama(client):
    h, _ = _daftar(client, hobi_ids=[4])
    lama = client.post("/rekomendasi", json={"mood": "cemas"}, headers=h).json()["kartu"][0]
    r = client.post(f"/rekomendasi/{lama['rekomendasi_id']}/ganti", headers=h)
    assert r.status_code == 200
    baru = r.json()
    assert baru["rekomendasi_id"] != lama["rekomendasi_id"]
    assert baru["aktivitas"]["id"] != lama["aktivitas"]["id"]
    assert baru["hobi"]["id"] == 4


def test_umpan_balik_boleh_diubah_dan_yang_ditolak_tidak_muncul_lagi(client):
    h, _ = _daftar(client, hobi_ids=[4])
    kartu = client.post("/rekomendasi", json={"mood": "cemas"}, headers=h).json()["kartu"][0]
    alamat = f"/rekomendasi/{kartu['rekomendasi_id']}/umpan-balik"

    r = client.post(alamat, json={"membantu": True}, headers=h)
    assert r.status_code == 200 and r.json()["umpan_balik"] is True
    r = client.post(alamat, json={"membantu": False}, headers=h)
    assert r.json()["umpan_balik"] is False

    ditolak = kartu["aktivitas"]["id"]
    for _ in range(15):
        b = client.post("/rekomendasi", json={"mood": "cemas"}, headers=h).json()
        assert ditolak not in {k["aktivitas"]["id"] for k in b["kartu"]}

    riwayat = client.get("/rekomendasi/riwayat?batas=100", headers=h).json()
    nilai = [x["umpan_balik"] for x in riwayat if x["rekomendasi_id"] == kartu["rekomendasi_id"]]
    assert nilai == [False]


def test_pilih_menandai_aktivitas_yang_akan_dicoba(client):
    h, _ = _daftar(client, hobi_ids=[4])
    kartu = client.post("/rekomendasi", json={"mood": "lelah"}, headers=h).json()["kartu"][0]
    assert kartu["dipilih"] is False
    r = client.post(f"/rekomendasi/{kartu['rekomendasi_id']}/pilih", headers=h)
    assert r.status_code == 200 and r.json()["dipilih"] is True


def test_rekomendasi_orang_lain_tidak_bisa_diakses(client):
    a, _ = _daftar(client, "a@contoh.com", [4])
    b, _ = _daftar(client, "b@contoh.com", [4])
    rid = client.post("/rekomendasi", json={"mood": "cemas"}, headers=a).json()["kartu"][0]["rekomendasi_id"]
    assert client.post(f"/rekomendasi/{rid}/ganti", headers=b).status_code == 404
    assert client.post(f"/rekomendasi/{rid}/pilih", headers=b).status_code == 404
    assert client.post(f"/rekomendasi/{rid}/umpan-balik", json={"membantu": True}, headers=b).status_code == 404
    assert client.post(f"/rekomendasi/{rid}/tambah-hobi", headers=b).status_code == 404


def test_tambah_hobi_dari_kartu_coba_hal_lain(client):
    h, _ = _daftar(client, hobi_ids=[1])
    coba = client.post("/rekomendasi", json={"mood": "marah"}, headers=h).json()["coba_lainnya"][0]
    r = client.post(f"/rekomendasi/{coba['rekomendasi_id']}/tambah-hobi", headers=h)
    assert r.status_code == 200
    assert coba["hobi"]["id"] in {x["id"] for x in r.json()}
    saya = client.get("/hobi/saya", headers=h).json()
    assert {x["id"] for x in saya} == {1, coba["hobi"]["id"]}


def test_mood_diambil_dari_percakapan_dan_tanpa_mood_ditolak(client):
    h, uid = _daftar(client, hobi_ids=[4])
    with client.Session() as db:
        db.add(Curhatan(pengguna_id=uid, sesi_id="sesi-uji-0001", teks="deg-degan", mood_id=_mood_id(db, "cemas")))
        db.add(Curhatan(pengguna_id=uid, sesi_id="sesi-uji-0003", teks="entah", mood_id=None))
        db.commit()

    r = client.post("/rekomendasi", json={"sesi_id": "sesi-uji-0001"}, headers=h)
    assert r.status_code == 200 and r.json()["mood"]["nama"] == "cemas"

    # percakapan tanpa mood terdeteksi: harus kirim mood manual
    assert client.post("/rekomendasi", json={"sesi_id": "sesi-uji-0003"}, headers=h).status_code == 422
    r = client.post("/rekomendasi", json={"sesi_id": "sesi-uji-0003", "mood": "bingung"}, headers=h)
    assert r.status_code == 200 and r.json()["mood"]["nama"] == "bingung"


def test_percakapan_berat_menunda_saran_dan_sesi_tidak_ada_ditolak(client):
    h, uid = _daftar(client, hobi_ids=[4])
    with client.Session() as db:
        c = Curhatan(pengguna_id=uid, sesi_id="sesi-uji-0002", teks="berat sekali", mood_id=None)
        db.add(c)
        db.flush()
        db.add(KejadianKrisis(pengguna_id=uid, curhatan_id=c.id))
        db.commit()

    r = client.post("/rekomendasi", json={"sesi_id": "sesi-uji-0002", "mood": "sedih"}, headers=h)
    assert r.status_code == 409
    assert client.post("/rekomendasi", json={"sesi_id": "sesi-tidak-ada", "mood": "sedih"}, headers=h).status_code == 404
    with client.Session() as db:
        assert db.scalar(select(Rekomendasi.id)) is None  # tidak ada saran yang dibuat


def test_riwayat_rekomendasi_urut_terbaru(client):
    h, _ = _daftar(client, hobi_ids=[4])
    client.post("/rekomendasi", json={"mood": "cemas"}, headers=h)
    riwayat = client.get("/rekomendasi/riwayat", headers=h).json()
    assert len(riwayat) == 4  # 1 kartu hobi + 3 ide hobi lain
    ids = [x["rekomendasi_id"] for x in riwayat]
    assert ids == sorted(ids, reverse=True)