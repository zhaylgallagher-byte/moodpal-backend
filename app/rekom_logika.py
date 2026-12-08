"""Logika pemilihan rekomendasi yang murni (tanpa database), supaya mudah diuji."""
import random

BOBOT_DASAR = 1.0
BONUS_DISUKAI = 3.0
BONUS_BELUM_DILIHAT = 0.5


def hitung_bobot(disukai: bool, baru_dilihat: bool) -> float:
    """Aktivitas yang pernah diberi jempol lebih sering muncul; yang baru saja ditampilkan sedikit dikurangi."""
    bobot = BOBOT_DASAR
    if disukai:
        bobot += BONUS_DISUKAI
    if not baru_dilihat:
        bobot += BONUS_BELUM_DILIHAT
    return bobot


def pilih_berbobot(kandidat: list, bobot: list[float], rng: random.Random):
    if not kandidat or len(kandidat) != len(bobot):
        raise ValueError("kandidat kosong atau tidak sepadan dengan bobot")
    return rng.choices(kandidat, weights=bobot, k=1)[0]


def urut_hobi(skor: dict[int, int], rng: random.Random) -> list[int]:
    """Hobi dengan skor umpan balik tertinggi lebih dulu; skor sama diacak."""
    ids = list(skor)
    rng.shuffle(ids)
    return sorted(ids, key=lambda h: -skor[h])  # sort stabil: urutan acak dipertahankan saat seri


def ringkas_feedback(daftar: list[tuple[int, int, bool]]) -> tuple[set[int], set[int], dict[int, int]]:
    """daftar: (aktivitas_id, hobi_id, membantu), urut dari lama ke baru.

    Mengembalikan (aktivitas disukai, aktivitas ditolak, skor per hobi).
    Untuk aktivitas yang sama, umpan balik terbaru yang berlaku.
    """
    terakhir: dict[int, bool] = {}
    skor_hobi: dict[int, int] = {}
    for aktivitas_id, hobi_id, membantu in daftar:
        terakhir[aktivitas_id] = membantu
        skor_hobi[hobi_id] = skor_hobi.get(hobi_id, 0) + (1 if membantu else -1)
    disukai = {a for a, m in terakhir.items() if m}
    ditolak = {a for a, m in terakhir.items() if not m}
    return disukai, ditolak, skor_hobi