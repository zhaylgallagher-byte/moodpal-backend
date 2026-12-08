"""Perhitungan grafik mood yang murni (tanpa database), supaya mudah diuji.

Semua waktu di database disimpan UTC. Hari "milik pengguna" dihitung dengan
offset jam perangkatnya (WITA = 8), supaya catatan pukul 23.00 WITA tidak
masuk ke hari berikutnya.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

NEGATIF_MAKS = 2.5     # rata-rata harian sampai angka ini dianggap negatif (cemas, sedih, marah)
BEDA_TURUN = 1.0       # turun sebesar ini dibanding minggu sebelumnya = pola menurun
TREN_AMBANG = 0.5      # selisih minimal agar tren disebut naik atau turun
MIN_HARI_DATA = 3      # data minimal per pekan untuk membandingkan dua pekan

# (waktu UTC naive, skor mood, nama mood)
Titik = tuple[datetime, int, str]


@dataclass
class TitikGrafik:
    tanggal: date  # harian: tanggalnya; mingguan: hari Senin pekan itu
    rata_rata: float | None
    jumlah: int
    mood_dominan: str | None
    skor_min: int | None
    skor_maks: int | None


def tanggal_lokal(waktu_utc: datetime, offset_jam: int) -> date:
    return (waktu_utc + timedelta(hours=offset_jam)).date()


def batas_utc(tanggal: date, offset_jam: int) -> datetime:
    """Awal hari lokal `tanggal`, dinyatakan dalam UTC (naive)."""
    return datetime(tanggal.year, tanggal.month, tanggal.day) - timedelta(hours=offset_jam)


def awal_minggu(tanggal: date) -> date:
    return tanggal - timedelta(days=tanggal.weekday())  # Senin


def mood_dominan(titik: list[Titik]) -> str | None:
    if not titik:
        return None
    hitung = Counter(nama for _, _, nama in titik)
    return sorted(hitung.items(), key=lambda x: (-x[1], x[0]))[0][0]  # seri: urut abjad


def _ringkas(tanggal: date, titik: list[Titik]) -> TitikGrafik:
    if not titik:
        return TitikGrafik(tanggal, None, 0, None, None, None)
    skor = [s for _, s, _ in titik]
    return TitikGrafik(
        tanggal=tanggal,
        rata_rata=round(sum(skor) / len(skor), 2),
        jumlah=len(titik),
        mood_dominan=mood_dominan(titik),
        skor_min=min(skor),
        skor_maks=max(skor),
    )


def grafik_harian(titik: list[Titik], dari: date, sampai: date, offset_jam: int) -> list[TitikGrafik]:
    per_hari: dict[date, list[Titik]] = defaultdict(list)
    for t in titik:
        per_hari[tanggal_lokal(t[0], offset_jam)].append(t)
    hasil, hari = [], dari
    while hari <= sampai:
        hasil.append(_ringkas(hari, per_hari.get(hari, [])))
        hari += timedelta(days=1)
    return hasil


def grafik_mingguan(titik: list[Titik], dari: date, sampai: date, offset_jam: int) -> list[TitikGrafik]:
    """Pekan dari pekan yang memuat `dari` sampai pekan yang memuat `sampai` (Senin sampai Minggu)."""
    per_minggu: dict[date, list[Titik]] = defaultdict(list)
    for t in titik:
        per_minggu[awal_minggu(tanggal_lokal(t[0], offset_jam))].append(t)
    hasil, minggu, akhir = [], awal_minggu(dari), awal_minggu(sampai)
    while minggu <= akhir:
        hasil.append(_ringkas(minggu, per_minggu.get(minggu, [])))
        minggu += timedelta(days=7)
    return hasil


def rata_harian(titik: list[Titik], offset_jam: int) -> dict[date, float]:
    """Rata-rata skor per hari (hanya hari yang ada datanya)."""
    per_hari: dict[date, list[int]] = defaultdict(list)
    for waktu, skor, _ in titik:
        per_hari[tanggal_lokal(waktu, offset_jam)].append(skor)
    return {h: sum(s) / len(s) for h, s in per_hari.items()}


def rata_periode(harian: dict[date, float], dari: date, sampai: date) -> tuple[float | None, int]:
    """Rata-rata dari rata-rata harian pada rentang itu, dan jumlah hari yang ada datanya."""
    nilai = [v for h, v in harian.items() if dari <= h <= sampai]
    if not nilai:
        return None, 0
    return round(sum(nilai) / len(nilai), 2), len(nilai)


def hitung_streak(tercatat: set[date], hari_ini: date) -> int:
    """Hari berturut-turut mencatat. Kalau hari ini belum mencatat, runtutan dari kemarin masih dihitung."""
    hari = hari_ini if hari_ini in tercatat else hari_ini - timedelta(days=1)
    n = 0
    while hari in tercatat:
        n += 1
        hari -= timedelta(days=1)
    return n


def tren(sekarang: float | None, sebelumnya: float | None) -> str | None:
    if sekarang is None or sebelumnya is None:
        return None
    selisih = sekarang - sebelumnya
    if selisih >= TREN_AMBANG:
        return "naik"
    if selisih <= -TREN_AMBANG:
        return "turun"
    return "stabil"


def deteksi_pola_menurun(harian: dict[date, float], hari_ini: date) -> tuple[bool, str | None]:
    """Dua aturan sederhana:
    1) tiga hari berturut-turut dengan rata-rata negatif, atau
    2) rata-rata 7 hari terakhir turun cukup jauh dibanding 7 hari sebelumnya.
    """
    akhir = hari_ini if hari_ini in harian else hari_ini - timedelta(days=1)
    tiga_hari = [akhir - timedelta(days=i) for i in range(3)]
    if all(h in harian and harian[h] <= NEGATIF_MAKS for h in tiga_hari):
        return True, "Suasana hatimu cenderung berat selama tiga hari berturut-turut."

    skrg, n_skrg = rata_periode(harian, hari_ini - timedelta(days=6), hari_ini)
    lalu, n_lalu = rata_periode(harian, hari_ini - timedelta(days=13), hari_ini - timedelta(days=7))
    if n_skrg >= MIN_HARI_DATA and n_lalu >= MIN_HARI_DATA and skrg <= lalu - BEDA_TURUN:
        return True, "Rata-rata suasana hatimu turun dibanding pekan lalu."
    return False, None