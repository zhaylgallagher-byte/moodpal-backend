"""Deteksi bahasa/dialek pesan pengguna dan arahan tambahan untuk model."""
import re

from .persona import _tampak_inggris

_KUPANG_KUAT = {"beta", "sonde", "katong", "kitong", "pung", "tarada", "ose", "bagitu", "bagini"}
_KUPANG_LEMAH = {"ko", "su", "deng", "lai", "jua", "kam", "dolo", "bata"}
_JAWA_KUAT = {"kowe", "ora", "wis", "opo", "piye", "mboten", "sampun", "nuwun", "iki", "kuwi"}
_JAWA_LEMAH = {"wae", "nek", "dadi", "nanging", "sing", "ndak"}
_SUNDA_KUAT = {"abdi", "teu", "naon", "kumaha", "atuh", "hayang", "geus", "euy"}
_SUNDA_LEMAH = {"pisan", "mah", "wae"}
_GAUL = {"gua", "gue", "gw", "lu", "lo", "elu", "elo"}

_INTI = (
    "ARAHAN BAHASA (wajib diikuti untuk balasan ini):\n"
    "- Pakai SATU bahasa dan SATU pasang kata ganti dari kalimat pertama sampai terakhir. "
    "Jangan mencampur 'aku/kamu' dengan 'gue/lo' atau dengan kata ganti daerah.\n"
    "- Ikuti gaya pesan TERAKHIR pengguna. Kalau gaya balasan-balasanmu sebelumnya di riwayat berbeda, abaikan gaya itu.\n"
)

_ARAHAN = {
    "kupang": (
        "- Pengguna menulis dalam Melayu Kupang / Indonesia timur. Balas SEPENUHNYA dalam gaya itu, "
        "dari kalimat pertama sampai terakhir.\n"
        "- Sebut dirimu 'beta'. Untuk menyebut pengguna, pakai kata yang ia pakai sendiri; kalau ia belum memakainya, "
        "pakai 'ko' atau hindari kata ganti sama sekali. Jangan pakai 'aku', 'kamu', 'gue', atau 'lo'.\n"
        "- Kosakata yang boleh dipakai: sonde (tidak), su (sudah), deng (dengan), katong (kita), dong (mereka), "
        "pung (punya), memang, serta 'e' atau 'lai' di akhir kalimat secara wajar.\n"
        "- Hindari kata gaul Jakarta seperti: banget, nggak, gitu, ngerasa, bikin, gimana, deh, sih.\n"
        "- Kalimat pendek dan hangat. Kalau ragu dengan satu kata daerah, pakai kata Indonesia yang sederhana, "
        "jangan mengarang kata.\n"
        "- Contoh nada (jangan disalin): 'Aduh, beta ikut rasa berat itu e. Ko su tahan lama sekali. "
        "Apa yang paling bikin ko sonde enak hari ini?'\n"
    ),
    "jawa": (
        "- Pengguna menulis dalam bahasa Jawa. Balas SEPENUHNYA dalam bahasa Jawa ngoko yang santai "
        "(ikuti kromo kalau pengguna memakainya).\n"
        "- Sebut dirimu 'aku' dan pengguna 'kowe'. Jangan mencampur dengan 'kamu', 'gue', 'lo', atau 'nggak'.\n"
        "- Kalau ragu dengan satu kata Jawa, pakai kata sederhana, jangan mengarang.\n"
    ),
    "sunda": (
        "- Pengguna menulis dalam bahasa Sunda. Balas SEPENUHNYA dalam bahasa Sunda yang akrab dan hangat.\n"
        "- Pakai kata ganti yang sama dengan yang dipakai pengguna. Jangan mencampur dengan 'gue', 'lo', atau 'kamu'.\n"
        "- Kalau ragu dengan satu kata Sunda, pakai kata sederhana, jangan mengarang.\n"
    ),
    "gaul": (
        "- Pengguna memakai gaya gaul (gue/lo). Balas dengan gaya yang sama: 'gue' untuk dirimu dan 'lo' untuk pengguna. "
        "Jangan memakai 'aku' atau 'kamu'. Tetap hangat dan tidak berlebihan.\n"
    ),
    "inggris": (
        "- Pengguna menulis dalam English. Balas SEPENUHNYA dalam English yang natural dan hangat, "
        "tanpa satu pun kata Indonesia.\n"
    ),
    "umum": (
        "- Cocokkan bahasa dan gaya pesan terakhir pengguna. Kalau pengguna memakai kata ganti tertentu "
        "(aku/kamu, gue/lo, beta/ko, kowe, dan sebagainya), pakai pasangan yang sama dan jangan dicampur.\n"
        "- Kalau pengguna mencampur dua bahasa, ikuti campurannya, tapi tetap satu pasang kata ganti.\n"
    ),
}


def _kata(teks: str) -> set[str]:
    return set(re.findall(r"[a-z']+", teks.lower()))


def _cocok(kata: set[str], kuat: set[str], lemah: set[str]) -> bool:
    return len(kata & kuat) >= 1 or len(kata & lemah) >= 2


def _teks_pengguna(pesan: list[dict], n: int) -> list[str]:
    hasil: list[str] = []
    for p in reversed(pesan):
        if p.get("role") != "user":
            continue
        isi = p.get("content", "")
        if isinstance(isi, list):
            isi = "".join(b.get("text", "") for b in isi if isinstance(b, dict))
        hasil.append(str(isi))
        if len(hasil) == n:
            break
    return list(reversed(hasil))


def deteksi_bahasa(pesan: list[dict]) -> str:
    """Kembalikan: kupang / jawa / sunda / gaul / inggris / umum."""
    teks = _teks_pengguna(pesan, 2)
    if not teks:
        return "umum"
    if _tampak_inggris(teks[-1]):
        return "inggris"
    kata = _kata(" ".join(teks))
    if _cocok(kata, _KUPANG_KUAT, _KUPANG_LEMAH):
        return "kupang"
    if _cocok(kata, _JAWA_KUAT, _JAWA_LEMAH):
        return "jawa"
    if _cocok(kata, _SUNDA_KUAT, _SUNDA_LEMAH):
        return "sunda"
    if kata & _GAUL:
        return "gaul"
    return "umum"


def arahan_bahasa(kode: str) -> str:
    return _INTI + _ARAHAN.get(kode, _ARAHAN["umum"])