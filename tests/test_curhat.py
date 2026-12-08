import pytest
from sqlalchemy import func, select

from app.chat import klien
from app.models import RiwayatMood
from app.models_krisis import KejadianKrisis
from app.nlp import predict, train


@pytest.fixture(autouse=True)
def tanpa_llm(monkeypatch):
    """Cegah panggilan API sungguhan walau file .env berisi API key."""

    def mati(system, pesan, max_tokens=400):
        raise klien.KlienTidakTersedia("dimatikan untuk test")

    monkeypatch.setattr(klien, "minta_balasan", mati)


@pytest.fixture(scope="module")
def model_terlatih(tmp_path_factory):
    jalur = tmp_path_factory.mktemp("model") / "mood.joblib"
    train.latih(jalur=jalur, evaluasi=False)
    mp = pytest.MonkeyPatch()
    mp.setattr(predict, "JALUR_MODEL", jalur)
    predict.reset_cache()
    yield jalur
    mp.undo()
    predict.reset_cache()


def _masuk(client, email="sari@contoh.com"):
    r = client.post(
        "/auth/register",
        json={"nama": "Sari", "email": email, "password": "rahasia123", "hobi_ids": [1, 4]},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_curhat_butuh_login(client):
    assert client.post("/curhat", json={"teks": "halo"}).status_code == 401


def test_curhat_teks_kosong_ditolak(client):
    r = client.post("/curhat", json={"teks": "   "}, headers=_masuk(client))
    assert r.status_code == 422


def test_curhat_memakai_template_saat_llm_tidak_tersedia(client):
    r = client.post("/curhat", json={"teks": "hari ini capek banget"}, headers=_masuk(client))
    assert r.status_code == 200
    b = r.json()
    assert b["mode"] == "template" and b["balasan"] and b["sesi_id"]
    assert b["risiko_krisis"] is False and b["bantuan"] is None
    assert b["tawarkan_rekomendasi"] is False


def test_curhat_memakai_balasan_llm_dan_mengirim_riwayat(client, monkeypatch):
    tertangkap = {}

    def fake(system, pesan, max_tokens=400):
        tertangkap["system"], tertangkap["pesan"] = system, pesan
        return "Aku dengerin kamu."

    monkeypatch.setattr(klien, "minta_balasan", fake)
    h = _masuk(client)
    sesi = client.post("/curhat", json={"teks": "hari ini berat banget"}, headers=h).json()["sesi_id"]
    r = client.post("/curhat", json={"teks": "aku capek", "sesi_id": sesi}, headers=h)

    assert r.json()["mode"] == "llm" and r.json()["balasan"] == "Aku dengerin kamu."
    pesan = tertangkap["pesan"]
    assert pesan[0] == {"role": "user", "content": "hari ini berat banget"}
    assert pesan[1]["role"] == "assistant"
    assert pesan[-1] == {"role": "user", "content": "aku capek"}
    assert "teman curhat" in tertangkap["system"]
    assert "Membaca" in tertangkap["system"] and "Menulis" in tertangkap["system"]


def test_curhat_krisis_memakai_prompt_krisis_dan_menampilkan_bantuan(client, monkeypatch):
    tertangkap = {}

    def fake(system, pesan, max_tokens=400):
        tertangkap["system"] = system
        return "Aku di sini bersamamu."

    monkeypatch.setattr(klien, "minta_balasan", fake)
    r = client.post("/curhat", json={"teks": "aku pengen mati aja"}, headers=_masuk(client))
    b = r.json()
    assert b["mode"] == "llm" and b["risiko_krisis"] is True and b["mood"] is None
    assert "melukai diri" in tertangkap["system"]
    assert any("119" in layanan["telepon"] for layanan in b["bantuan"]["layanan"])
    assert b["tawarkan_rekomendasi"] is False


def test_curhat_krisis_tanpa_llm_memakai_pesan_tetap_dan_dicatat(client):
    r = client.post("/curhat", json={"teks": "aku pengen mati aja"}, headers=_masuk(client))
    b = r.json()
    assert b["mode"] == "template" and ("119" in b["balasan"] or "hubungi" in b["balasan"].lower())
    assert b["risiko_krisis"] is True and b["bantuan"] is not None
    with client.Session() as db:
        assert db.scalar(select(func.count()).select_from(KejadianKrisis)) == 1
        assert db.scalar(select(func.count()).select_from(RiwayatMood)) == 0  # mood tidak dicatat saat krisis


def test_curhat_menyimpan_mood_yang_yakin(client, model_terlatih):
    h = _masuk(client)
    r = client.post(
        "/curhat", json={"teks": "besok presentasi, deg-degan parah, takut lupa materi"}, headers=h
    )
    b = r.json()
    assert b["yakin"] is True and b["mood"]["nama"] == "cemas"
    riwayat = client.get(f"/curhat/{b['sesi_id']}", headers=h).json()
    assert len(riwayat) == 1 and riwayat[0]["mood"] == "cemas" and riwayat[0]["balasan"]
    with client.Session() as db:
        assert db.scalar(select(func.count()).select_from(RiwayatMood)) == 1


def test_curhat_tetap_jalan_tanpa_model_mood(client, monkeypatch, tmp_path):
    monkeypatch.setattr(predict, "JALUR_MODEL", tmp_path / "tidak_ada.joblib")
    predict.reset_cache()
    r = client.post("/curhat", json={"teks": "aku capek banget"}, headers=_masuk(client))
    assert r.status_code == 200 and r.json()["mood"] is None
    predict.reset_cache()


def test_tawarkan_rekomendasi_mulai_giliran_kedua(client):
    h = _masuk(client)
    r1 = client.post("/curhat", json={"teks": "aku lagi bingung"}, headers=h).json()
    r2 = client.post("/curhat", json={"teks": "iya bingung banget", "sesi_id": r1["sesi_id"]}, headers=h).json()
    assert r1["tawarkan_rekomendasi"] is False and r2["tawarkan_rekomendasi"] is True


def test_sesi_orang_lain_tidak_bisa_dipakai(client):
    a = _masuk(client, "a@contoh.com")
    b = _masuk(client, "b@contoh.com")
    sesi = client.post("/curhat", json={"teks": "halo, aku mau cerita"}, headers=a).json()["sesi_id"]
    assert client.post("/curhat", json={"teks": "halo", "sesi_id": sesi}, headers=b).status_code == 404
    assert client.get(f"/curhat/{sesi}", headers=b).status_code == 404
    assert client.delete(f"/curhat/{sesi}", headers=b).status_code == 404


def test_daftar_dan_hapus_sesi(client):
    h = _masuk(client)
    sesi = client.post("/curhat", json={"teks": "halo, aku mau cerita"}, headers=h).json()["sesi_id"]
    client.post("/curhat", json={"teks": "lanjut ya", "sesi_id": sesi}, headers=h)

    daftar = client.get("/curhat", headers=h).json()
    assert len(daftar) == 1 and daftar[0]["jumlah"] == 2

    assert client.delete(f"/curhat/{sesi}", headers=h).status_code == 204
    assert client.get(f"/curhat/{sesi}", headers=h).status_code == 404
    assert client.get("/curhat", headers=h).json() == []