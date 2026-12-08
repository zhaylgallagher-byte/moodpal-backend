"""Pembersihan teks curhatan sebelum masuk ke model.

Teks curhat Indonesia biasanya penuh singkatan, huruf berulang, dan bahasa gaul
("gak bgt capekkk"). Fungsi bersihkan() menyeragamkannya. Stemming dengan
PySastrawi bersifat opsional (stem=True) dan hanya dipakai kalau modelnya
dilatih dengan opsi yang sama.
"""
import re
import unicodedata

# Bentuk gaul/singkatan -> bentuk baku.
SLANG = {
    "gak": "tidak", "ga": "tidak", "nggak": "tidak", "ngga": "tidak", "enggak": "tidak",
    "engga": "tidak", "tdk": "tidak", "gk": "tidak", "nggk": "tidak", "tak": "tidak",
    "gatau": "tidak tahu", "gtau": "tidak tahu", "gatahu": "tidak tahu",
    "bgt": "banget", "bngt": "banget", "bgd": "banget",
    "udah": "sudah", "udh": "sudah", "sdh": "sudah", "dah": "sudah",
    "blm": "belum", "belom": "belum", "lg": "lagi", "yg": "yang", "dgn": "dengan",
    "krn": "karena", "karna": "karena", "tp": "tapi", "jg": "juga", "emg": "memang",
    "emang": "memang", "kalo": "kalau", "klo": "kalau", "trs": "terus", "tdi": "tadi",
    "dpt": "dapat", "dapet": "dapat", "gimana": "bagaimana", "gmn": "bagaimana",
    "aja": "saja", "doang": "saja", "kayak": "seperti", "kaya": "seperti",
    "gue": "saya", "gua": "saya", "gw": "saya", "aku": "saya", "lu": "kamu", "lo": "kamu",
    "pengen": "ingin", "pgn": "ingin", "pingin": "ingin", "mau": "ingin",
    "males": "malas", "mager": "malas",
    "capek": "lelah", "cape": "lelah", "capai": "lelah", "kecapekan": "kelelahan",
    "seneng": "senang", "sebel": "kesal", "kesel": "kesal", "bete": "kesal",
    "kangen": "rindu", "nangis": "menangis", "jgn": "jangan", "bkn": "bukan",
}

_URL = re.compile(r"https?://\S+|www\.\S+")
_MENTION = re.compile(r"[@#]\w+")
_ULANG_HURUF = re.compile(r"(.)\1{2,}")          # sedihhhh -> sedih
_ULANG_ANGKA = re.compile(r"\b([a-z]+)2\b")      # gara2 -> gara gara
_BUKAN_HURUF = re.compile(r"[^a-z0-9\s]")
_stemmer = None


def _ambil_stemmer():
    global _stemmer
    if _stemmer is None:
        from Sastrawi.Stemmer.StemmerFactory import StemmerFactory  # pip install PySastrawi

        _stemmer = StemmerFactory().create_stemmer()
    return _stemmer


def bersihkan(teks: str, stem: bool = False) -> str:
    t = unicodedata.normalize("NFKC", teks).lower()
    t = _URL.sub(" ", t)
    t = _MENTION.sub(" ", t)
    t = _ULANG_HURUF.sub(r"\1", t)
    t = _ULANG_ANGKA.sub(r"\1 \1", t)
    t = _BUKAN_HURUF.sub(" ", t)
    kata = " ".join(SLANG.get(k, k) for k in t.split())
    if stem and kata:
        kata = _ambil_stemmer().stem(kata)
    return kata