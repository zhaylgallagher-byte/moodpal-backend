import random

import pytest

from app.rekom_logika import hitung_bobot, pilih_berbobot, ringkas_feedback, urut_hobi


def test_bobot_naik_untuk_yang_disukai_dan_turun_untuk_yang_baru_dilihat():
    assert hitung_bobot(False, True) == 1.0
    assert hitung_bobot(False, False) == 1.5
    assert hitung_bobot(True, True) == 4.0
    assert hitung_bobot(True, False) == 4.5


def test_pilih_berbobot_condong_ke_bobot_besar():
    rng = random.Random(1)
    hasil = [pilih_berbobot(["a", "b"], [1.0, 9.0], rng) for _ in range(1000)]
    assert hasil.count("b") > 800


def test_pilih_berbobot_menolak_kandidat_kosong():
    with pytest.raises(ValueError):
        pilih_berbobot([], [], random.Random(1))


def test_urut_hobi_skor_tertinggi_dulu():
    assert urut_hobi({1: 0, 2: 3, 3: -1}, random.Random(5)) == [2, 1, 3]


def test_ringkas_feedback_yang_terbaru_berlaku():
    daftar = [(10, 1, True), (10, 1, False), (11, 2, True)]
    disukai, ditolak, skor = ringkas_feedback(daftar)
    assert disukai == {11} and ditolak == {10}
    assert skor == {1: 0, 2: 1}