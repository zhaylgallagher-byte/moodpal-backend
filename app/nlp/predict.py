"""Memakai model yang sudah dilatih untuk menebak mood dari teks."""
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import sklearn

from app.nlp.krisis import terindikasi_krisis
from app.nlp.preprocess import bersihkan

JALUR_MODEL = Path(__file__).parent / "artefak" / "mood_model.joblib"

# Di bawah angka ini, tebakan dianggap kurang yakin: aplikasi sebaiknya bertanya
# lanjutan, bukan langsung menyimpulkan.
AMBANG_YAKIN = 0.50

_cache = None


class ModelBelumAda(RuntimeError):
    pass


@dataclass
class HasilDeteksi:
    mood: str
    keyakinan: float
    yakin: bool
    alternatif: list[tuple[str, float]] = field(default_factory=list)
    risiko_krisis: bool = False


def reset_cache() -> None:
    global _cache
    _cache = None


def muat_model() -> dict:
    global _cache
    if _cache is None:
        if not JALUR_MODEL.exists():
            raise ModelBelumAda("Model belum dilatih. Jalankan: py -m app.nlp.train")
        paket = joblib.load(JALUR_MODEL)
        if paket.get("sklearn") != sklearn.__version__:
            warnings.warn(
                f"Model dilatih dengan scikit-learn {paket.get('sklearn')}, "
                f"sekarang {sklearn.__version__}. Latih ulang bila ada masalah."
            )
        _cache = paket
    return _cache


def deteksi(teks: str) -> HasilDeteksi:
    paket = muat_model()
    bersih = bersihkan(teks, paket["stem"])
    if not bersih:
        raise ValueError("Teks tidak berisi kata yang bisa dianalisis")

    peluang = paket["pipeline"].predict_proba([bersih])[0]
    urut = sorted(((str(m), float(p)) for m, p in zip(paket["labels"], peluang)), key=lambda x: -x[1])
    mood, tertinggi = urut[0]
    return HasilDeteksi(
        mood=mood,
        keyakinan=round(tertinggi, 3),
        yakin=tertinggi >= AMBANG_YAKIN,
        alternatif=[(m, round(p, 3)) for m, p in urut[1:3]],
        risiko_krisis=terindikasi_krisis(teks),
    )