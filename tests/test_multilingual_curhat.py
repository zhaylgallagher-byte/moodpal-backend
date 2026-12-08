"""Test pengujian curhat multibahasa dan deteksi krisis internasional."""
from app.nlp.krisis import terindikasi_krisis


def test_deteksi_krisis_indonesia():
    assert terindikasi_krisis("aku rasanya pengen bunuh diri aja") is True
    assert terindikasi_krisis("capek hidup, gak ada gunanya lagi") is True
    assert terindikasi_krisis("hari ini cuma lelah kerjaan numpuk") is False


def test_deteksi_krisis_international_english():
    assert terindikasi_krisis("I want to die, everything is too much") is True
    assert terindikasi_krisis("I feel like I want to end my life") is True
    assert terindikasi_krisis("I am thinking about suicide") is True
    assert terindikasi_krisis("I can't take this anymore, better off dead") is True
    assert terindikasi_krisis("I'm just tired after studying all day") is False


def test_curhat_multibahasa_endpoint(client, auth_headers):
    # Test curhat bahasa Inggris tidak error dan diproses
    res = client.post(
        "/curhat",
        json={"teks": "I'm feeling really lonely and overwhelmed today."},
        headers=auth_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert "balasan" in data
    assert data["risiko_krisis"] is False

    # Test curhat krisis bahasa Inggris
    res_krisis = client.post(
        "/curhat",
        json={"teks": "I feel so hopeless and I just want to die"},
        headers=auth_headers,
    )
    assert res_krisis.status_code == 200
    data_krisis = res_krisis.json()
    assert data_krisis["risiko_krisis"] is True
    assert data_krisis["bantuan"] is not None
