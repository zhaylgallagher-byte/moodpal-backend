"""Jaring pengaman: mendeteksi kata-kata yang mengarah ke menyakiti diri.

INI BUKAN PENGGANTI PENILAIAN PROFESIONAL. Pencocokan kata kunci pasti punya
salah negatif (ada yang lolos) dan salah positif (candaan seperti "malu banget,
pengen mati aja"). Hasilnya dipakai agar aplikasi menampilkan pesan peduli dan
informasi bantuan, bukan untuk mendiagnosis.
"""
import re

from app.nlp.preprocess import bersihkan

# Pola multibahasa (Indonesia & Internasional/Inggris) untuk deteksi krisis & self-harm
_POLA = [
    # Bahasa Indonesia
    r"bunuh diri",
    r"(meng)?akhiri hidup",
    r"ingin mati",
    r"lebih baik (saya )?mati",
    r"mati saja",
    r"tidak ingin hidup",
    r"tidak ada gunanya (saya )?hidup",
    r"(me)?lukai diri",
    r"(meny)?akiti diri",
    r"self ?harm",
    r"hilang (selamanya|dari dunia)",
    r"tidak ingin ada lagi",
    r"capek hidup",
    r"lelah hidup",
    
    # English / International Patterns
    r"suicid(e|al)",
    r"kill myself",
    r"end my life",
    r"want to die",
    r"wanna die",
    r"better off dead",
    r"hurt myself",
    r"harm myself",
    r"cutting myself",
    r"no reason to live",
    r"don'?t want to live",
    r"done with life",
    r"can'?t take this anymore",
]
_REGEX = re.compile("|".join(_POLA), re.IGNORECASE)


def terindikasi_krisis(teks: str) -> bool:
    """Mengecek apakah teks mengandung indikasi krisis atau dorongan melukai diri."""
    # Periksa teks asli (huruf kecil) agar pola bahasa Inggris tidak rusak oleh stemmer/slang Indo
    teks_lower = teks.lower()
    if _REGEX.search(teks_lower):
        return True
    # Periksa juga teks hasil normalisasi slang Indonesia
    return bool(_REGEX.search(bersihkan(teks)))