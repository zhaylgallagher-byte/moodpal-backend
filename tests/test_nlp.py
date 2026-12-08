import pytest

from app.nlp import predict, train
from app.nlp.krisis import terindikasi_krisis
from app.nlp.preprocess import bersihkan


@pytest.fixture(scope="module")
def model_terlatih(tmp_path_factory):
    """Latih model kecil ke folder sementara, lalu arahkan predict ke sana."""
    jalur = tmp_path_factory.mktemp("model") / "mood.joblib"
    train.latih(jalur=jalur, evaluasi=False)
    mp = pytest.MonkeyPatch()
    mp.setattr(predict, "JALUR_MODEL", jalur)
    predict.reset_cache()
    yield jalur
    mp.undo()
    predict.reset_cache()


# --- pembersihan teks ---------------------------------------------------------
def test_bersihkan_menyeragamkan_bahasa_gaul():
    assert bersihkan("Gak enak bgt, capekkk!!! http://x.co") == "tidak enak banget lelah"


def test_bersihkan_kata_ulang_dan_tanda_baca():
    assert bersihkan("Gara2 dia, aku jadi kesel...") == "gara gara dia saya jadi kesal"


# --- jaring pengaman ----------------------------------------------------------
def test_krisis_terdeteksi():
    for teks in [
        "aku pengen mati aja",
        "Aku ingin mengakhiri hidupku",
        "kepikiran bunuh diri terus",
        "aku mau melukai diri sendiri",
    ]:
        assert terindikasi_krisis(teks), teks


def test_krisis_tidak_salah_untuk_kalimat_biasa():
    for teks in [
        "mati lampu seharian, kesel banget",
        "aku lagi senang banget hari ini",
        "capek banget, pengen tidur",
        "dia menyakiti hatiku",
    ]:
        assert not terindikasi_krisis(teks), teks


# --- model --------------------------------------------------------------------
def test_deteksi_kalimat_yang_jelas(model_terlatih):
    kasus = {
        "aku kesal banget, dia bohongin aku lagi": "marah",
        "deg-degan banget besok sidang, takut gagal": "cemas",
        "capek banget seminggu ini lembur terus": "lelah",
        "hari ini ya gitu gitu aja": "netral",
    }
    for teks, harapan in kasus.items():
        hasil = predict.deteksi(teks)
        assert hasil.mood == harapan, f"{teks!r} -> {hasil.mood}"
        assert isinstance(hasil.mood, str) and 0 < hasil.keyakinan <= 1


def test_deteksi_teks_tanpa_kata_ditolak(model_terlatih):
    with pytest.raises(ValueError):
        predict.deteksi("!!! ???")


# --- endpoint -----------------------------------------------------------------
def _token(client):
    r = client.post(
        "/auth/register",
        json={"nama": "Sari", "email": "sari@contoh.com", "password": "rahasia123"},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_endpoint_deteksi_butuh_login(client, model_terlatih):
    assert client.post("/mood/deteksi", json={"teks": "aku sedih banget"}).status_code == 401


def test_endpoint_deteksi_berhasil(client, model_terlatih):
    r = client.post("/mood/deteksi", json={"teks": "aku kesal banget, dia bohongin aku"}, headers=_token(client))
    assert r.status_code == 200
    body = r.json()
    assert body["mood"]["nama"] == "marah"
    assert body["risiko_krisis"] is False
    assert len(body["alternatif"]) == 2


def test_endpoint_deteksi_menandai_risiko_krisis(client, model_terlatih):
    r = client.post("/mood/deteksi", json={"teks": "aku pengen mati aja"}, headers=_token(client))
    assert r.status_code == 200
    assert r.json()["risiko_krisis"] is True


def test_endpoint_deteksi_503_jika_model_belum_dilatih(client, monkeypatch, tmp_path):
    monkeypatch.setattr(predict, "JALUR_MODEL", tmp_path / "tidak_ada.joblib")
    predict.reset_cache()
    r = client.post("/mood/deteksi", json={"teks": "aku sedih banget"}, headers=_token(client))
    assert r.status_code == 503
    predict.reset_cache()