"""Latih model deteksi mood.

    py -m app.nlp.train            # latih, evaluasi, simpan
    py -m app.nlp.train --stem     # pakai stemmer PySastrawi (pip install PySastrawi)

Alur: (1) validasi silang 5 lipatan pada data latih, (2) uji pada data terpisah
(curhatan_uji.txt), (3) latih ulang dengan semua data, lalu simpan.
"""
import argparse
from pathlib import Path

import joblib
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import FeatureUnion, Pipeline

from app.nlp import predict
from app.nlp.preprocess import bersihkan

FOLDER_DATA = Path(__file__).parent / "data"
DATA_LATIH = FOLDER_DATA / "curhatan_latih.txt"
DATA_UJI = FOLDER_DATA / "curhatan_uji.txt"
LABEL_SAH = {"senang", "netral", "bingung", "lelah", "cemas", "sedih", "marah"}


def baca_data(jalur: Path) -> tuple[list[str], list[str]]:
    """Format tiap baris:  label|kalimat   (baris kosong dan awalan # dilewati)."""
    teks, label = [], []
    for nomor, baris in enumerate(jalur.read_text(encoding="utf-8").splitlines(), 1):
        baris = baris.strip()
        if not baris or baris.startswith("#"):
            continue
        lbl, sep, kalimat = baris.partition("|")
        lbl, kalimat = lbl.strip(), kalimat.strip()
        if not sep or lbl not in LABEL_SAH or not kalimat:
            raise ValueError(f"{jalur.name} baris {nomor} tidak valid: {baris[:60]!r}")
        teks.append(kalimat)
        label.append(lbl)
    return teks, label


def bangun_pipeline() -> Pipeline:
    return Pipeline([
        ("fitur", FeatureUnion([
            ("kata", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ("karakter", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
        ])),
        ("klasifikasi", LogisticRegression(C=20, max_iter=3000, class_weight="balanced")),
    ])


def latih(stem: bool = False, jalur: Path | None = None, evaluasi: bool = True) -> dict:
    jalur = jalur or predict.JALUR_MODEL
    x_latih, y_latih = baca_data(DATA_LATIH)
    x_uji, y_uji = baca_data(DATA_UJI)
    b_latih = [bersihkan(t, stem) for t in x_latih]
    b_uji = [bersihkan(t, stem) for t in x_uji]

    metrik: dict = {"jumlah_latih": len(b_latih), "jumlah_uji": len(b_uji)}
    if evaluasi:
        lipatan = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        pred_cv = cross_val_predict(bangun_pipeline(), b_latih, y_latih, cv=lipatan)
        metrik["akurasi_cv"] = accuracy_score(y_latih, pred_cv)
        metrik["f1_makro_cv"] = f1_score(y_latih, pred_cv, average="macro")

        pred_uji = bangun_pipeline().fit(b_latih, y_latih).predict(b_uji)
        metrik["akurasi_uji"] = accuracy_score(y_uji, pred_uji)
        metrik["f1_makro_uji"] = f1_score(y_uji, pred_uji, average="macro")
        metrik["laporan_uji"] = classification_report(y_uji, pred_uji, zero_division=0)

    final = bangun_pipeline().fit(b_latih + b_uji, y_latih + y_uji)
    jalur.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"pipeline": final, "labels": [str(c) for c in final.classes_], "stem": stem, "sklearn": sklearn.__version__},
        jalur,
    )
    metrik["jalur_model"] = str(jalur)
    return metrik


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stem", action="store_true", help="pakai stemmer PySastrawi")
    m = latih(stem=ap.parse_args().stem)
    print(f"Data latih: {m['jumlah_latih']} kalimat | data uji: {m['jumlah_uji']} kalimat")
    print(f"Validasi silang 5 lipatan : akurasi {m['akurasi_cv']:.1%} | F1 makro {m['f1_makro_cv']:.3f}")
    print(f"Uji pada data terpisah    : akurasi {m['akurasi_uji']:.1%} | F1 makro {m['f1_makro_uji']:.3f}")
    print(m["laporan_uji"])
    print(f"Model disimpan di: {m['jalur_model']}")


if __name__ == "__main__":
    main()