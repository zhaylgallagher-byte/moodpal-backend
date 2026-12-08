from datetime import date, datetime, timedelta

from app.grafik_logika import (
    batas_utc,
    deteksi_pola_menurun,
    grafik_harian,
    grafik_mingguan,
    hitung_streak,
    mood_dominan,
    rata_harian,
    rata_periode,
    tanggal_lokal,
    tren,
)

WITA = 8


def test_tanggal_lokal_dan_batas_utc_memakai_offset():
    # 17.00 UTC = 01.00 WITA keesokan harinya
    assert tanggal_lokal(datetime(2026, 11, 15, 17, 0), WITA) == date(2026, 11, 16)
    assert tanggal_lokal(datetime(2026, 11, 15, 15, 59), WITA) == date(2026, 11, 15)
    assert batas_utc(date(2026, 11, 16), WITA) == datetime(2026, 11, 15, 16, 0)


def test_grafik_harian_mengisi_hari_kosong_dan_menghitung_rata_rata():
    titik = [
        (datetime(2026, 11, 10, 2, 0), 5, "senang"),
        (datetime(2026, 11, 10, 9, 0), 1, "sedih"),
        (datetime(2026, 11, 12, 3, 0), 2, "cemas"),
    ]
    hasil = grafik_harian(titik, date(2026, 11, 10), date(2026, 11, 12), WITA)
    assert [h.tanggal for h in hasil] == [date(2026, 11, 10), date(2026, 11, 11), date(2026, 11, 12)]
    assert hasil[0].rata_rata == 3.0 and hasil[0].jumlah == 2
    assert (hasil[0].skor_min, hasil[0].skor_maks) == (1, 5)
    assert hasil[1].rata_rata is None and hasil[1].jumlah == 0 and hasil[1].mood_dominan is None
    assert hasil[2].mood_dominan == "cemas"


def test_catatan_malam_masuk_ke_hari_lokal_yang_benar():
    titik = [(datetime(2026, 11, 10, 16, 30), 2, "cemas")]  # 00.30 WITA tanggal 11
    hasil = grafik_harian(titik, date(2026, 11, 10), date(2026, 11, 11), WITA)
    assert hasil[0].jumlah == 0 and hasil[1].jumlah == 1


def test_grafik_mingguan_dikelompokkan_per_senin():
    titik = [
        (datetime(2026, 11, 9, 4, 0), 4, "netral"),   # Senin 9 Nov
        (datetime(2026, 11, 15, 4, 0), 2, "cemas"),   # Minggu 15 Nov, pekan yang sama
        (datetime(2026, 11, 17, 4, 0), 5, "senang"),  # Selasa 17 Nov, pekan berikutnya
    ]
    hasil = grafik_mingguan(titik, date(2026, 11, 2), date(2026, 11, 17), WITA)
    assert [h.tanggal for h in hasil] == [date(2026, 11, 2), date(2026, 11, 9), date(2026, 11, 16)]
    assert hasil[0].jumlah == 0
    assert hasil[1].rata_rata == 3.0 and hasil[1].jumlah == 2
    assert hasil[2].rata_rata == 5.0
    assert all(h.tanggal.weekday() == 0 for h in hasil)


def test_mood_dominan_seri_diurut_abjad():
    titik = [(datetime(2026, 1, 1), 1, "sedih"), (datetime(2026, 1, 2), 5, "senang")]
    assert mood_dominan(titik) == "sedih"
    assert mood_dominan([]) is None


def test_hitung_streak():
    hari_ini = date(2026, 11, 16)
    assert hitung_streak({date(2026, 11, 16), date(2026, 11, 15), date(2026, 11, 14)}, hari_ini) == 3
    # hari ini belum mencatat: runtutan dari kemarin tetap dihitung
    assert hitung_streak({date(2026, 11, 15), date(2026, 11, 14)}, hari_ini) == 2
    # kemarin bolong: runtutan putus
    assert hitung_streak({date(2026, 11, 14)}, hari_ini) == 0
    assert hitung_streak(set(), hari_ini) == 0


def test_tren():
    assert tren(4.0, 3.0) == "naik"
    assert tren(2.0, 3.0) == "turun"
    assert tren(3.2, 3.0) == "stabil"
    assert tren(None, 3.0) is None


def test_rata_periode_dan_rata_harian():
    titik = [
        (datetime(2026, 11, 10, 2, 0), 5, "senang"),
        (datetime(2026, 11, 10, 3, 0), 3, "bingung"),
        (datetime(2026, 11, 11, 3, 0), 1, "sedih"),
    ]
    harian = rata_harian(titik, WITA)
    assert harian == {date(2026, 11, 10): 4.0, date(2026, 11, 11): 1.0}
    assert rata_periode(harian, date(2026, 11, 10), date(2026, 11, 11)) == (2.5, 2)
    assert rata_periode(harian, date(2026, 12, 1), date(2026, 12, 2)) == (None, 0)


def test_pola_menurun_tiga_hari_negatif():
    hari_ini = date(2026, 11, 16)
    harian = {hari_ini - timedelta(days=i): 1.5 for i in range(3)}
    ya, alasan = deteksi_pola_menurun(harian, hari_ini)
    assert ya is True and "tiga hari" in alasan


def test_pola_menurun_tidak_muncul_kalau_ada_hari_bagus_atau_data_bolong():
    hari_ini = date(2026, 11, 16)
    campur = {hari_ini: 1.0, hari_ini - timedelta(days=1): 4.0, hari_ini - timedelta(days=2): 1.0}
    assert deteksi_pola_menurun(campur, hari_ini)[0] is False
    bolong = {hari_ini: 1.0, hari_ini - timedelta(days=2): 1.0}
    assert deteksi_pola_menurun(bolong, hari_ini)[0] is False
    assert deteksi_pola_menurun({}, hari_ini) == (False, None)


def test_pola_menurun_dari_perbandingan_dua_pekan():
    hari_ini = date(2026, 11, 16)
    harian = {}
    for i in (0, 2, 4):          # pekan ini: sedang-rendah tapi tidak ekstrem
        harian[hari_ini - timedelta(days=i)] = 3.0
    for i in (8, 10, 12):        # pekan lalu: bagus
        harian[hari_ini - timedelta(days=i)] = 4.5
    ya, alasan = deteksi_pola_menurun(harian, hari_ini)
    assert ya is True and "pekan lalu" in alasan

    harian_data_sedikit = {hari_ini: 3.0, hari_ini - timedelta(days=8): 4.5}
    assert deteksi_pola_menurun(harian_data_sedikit, hari_ini)[0] is False