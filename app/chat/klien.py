"""Klien chatbot: memanggil Gemini API (tier gratis) lewat REST.

Beberapa model dicoba bergantian. Kalau model pertama lambat, model berikutnya ikut dijalankan
sekaligus (hedging) dan jawaban tercepat yang dipakai. Model yang sedang padat dilewati sementara
(cooldown), supaya pesan berikutnya tidak perlu menunggu model yang bermasalah.
"""
import concurrent.futures as cf
import logging
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from .bahasa import arahan_bahasa, deteksi_bahasa

log = logging.getLogger(__name__)

# Kunci disimpan di .env.gemini (di folder backend), terpisah dari .env lama.
_BASE = Path(__file__).resolve().parents[2]
load_dotenv(_BASE / ".env.gemini")

_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

model_terakhir: str | None = None  # model yang terakhir berhasil menjawab
gagal_terakhir: list[str] = []  # alasan model yang gagal pada panggilan terakhir

# Satu klien HTTP dan satu kumpulan thread dipakai ulang.
_http: httpx.Client | None = None
_pool = cf.ThreadPoolExecutor(max_workers=8, thread_name_prefix="gemini")

# nama model -> waktu (monotonic) kapan boleh dicoba lagi
_cooldown: dict[str, float] = {}
_TANDA_PADAT = ("HTTP 503", "HTTP 429", "HTTP 500", "read timeout", "connect timeout")


def _klien_http() -> httpx.Client:
    global _http
    if _http is None:
        _http = httpx.Client(
            limits=httpx.Limits(max_keepalive_connections=4, keepalive_expiry=60),
        )
    return _http


class KlienTidakTersedia(Exception):
    """Dilempar kalau kunci API belum diisi."""


class _SalahBerpikir(Exception):
    """Model menolak pengaturan tingkat berpikir."""


def _daftar_model() -> list[tuple[str, str]]:
    mentah = (
        os.getenv("GEMINI_MODELS")
        or os.getenv("GEMINI_MODEL")
        or "gemini-3.1-flash-lite:minimal,gemini-3.8-flash:low,gemini-3.5-flash-lite:minimal"
    ).strip()
    bawaan = (os.getenv("GEMINI_THINKING") or "low").strip().lower()
    hasil: list[tuple[str, str]] = []
    for item in mentah.split(","):
        item = item.strip()
        if not item:
            continue
        nama, _, level = item.partition(":")
        hasil.append((nama.strip(), level.strip().lower() or bawaan))
    return hasil


def _urutan_model() -> list[tuple[str, str]]:
    """Model yang sehat dulu; yang sedang cooldown ditaruh di belakang sebagai cadangan terakhir."""
    sekarang = time.monotonic()
    semua = _daftar_model()
    sehat = [m for m in semua if _cooldown.get(m[0], 0) <= sekarang]
    padat = [m for m in semua if _cooldown.get(m[0], 0) > sekarang]
    return sehat + padat


def _tandai_gagal(nama: str, alasan: str) -> None:
    if any(t in alasan for t in _TANDA_PADAT):
        _cooldown[nama] = time.monotonic() + float(os.getenv("GEMINI_COOLDOWN") or 90)


def _teks(isi) -> str:
    if isinstance(isi, str):
        return isi
    if isinstance(isi, list):
        return "".join(b.get("text", "") for b in isi if isinstance(b, dict))
    return str(isi)


def _susun_contents(pesan: list[dict]) -> list[dict]:
    """Ubah riwayat {role, content} ke format Gemini (user/model, berselang-seling)."""
    hasil: list[dict] = []
    for p in pesan:
        role = "model" if p.get("role") == "assistant" else "user"
        teks = _teks(p.get("content", "")).strip()
        if not teks:
            continue
        if not hasil and role == "model":
            continue  # percakapan harus dimulai dari pengguna
        if hasil and hasil[-1]["role"] == role:
            hasil[-1]["parts"][0]["text"] += "\n" + teks
        else:
            hasil.append({"role": role, "parts": [{"text": teks}]})
    return hasil


def _ringkas_error(resp: httpx.Response) -> str:
    try:
        return str(resp.json()["error"]["message"])[:140]
    except Exception:
        return resp.text[:140]


def _panggil(kunci: str, model: str, level: str, system: str, contents: list[dict], batas: float) -> str:
    config: dict = {"maxOutputTokens": 1024}
    if level and level != "off":
        config["thinkingConfig"] = {"thinkingLevel": level}

    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": config,
    }
    headers = {"x-goog-api-key": kunci, "Content-Type": "application/json"}

    try:
        resp = _klien_http().post(
            _URL.format(model=model),
            json=body,
            headers=headers,
            timeout=httpx.Timeout(batas, connect=min(5.0, batas)),
        )
    except httpx.ConnectTimeout as e:
        raise RuntimeError("gagal tersambung ke Google (connect timeout)") from e
    except httpx.ReadTimeout as e:
        raise RuntimeError(f"tersambung, tapi tidak dibalas dalam {batas:.0f} dtk (read timeout)") from e
    except httpx.HTTPError as e:
        raise RuntimeError(f"gangguan jaringan ({type(e).__name__})") from e

    if resp.status_code == 400 and "thinking" in resp.text.lower():
        raise _SalahBerpikir()
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {_ringkas_error(resp)}")

    data = resp.json()
    kandidat = data.get("candidates") or []
    if not kandidat:
        raise RuntimeError(f"tanpa jawaban: {data.get('promptFeedback')}")

    bagian = kandidat[0].get("content", {}).get("parts", [])
    teks = "".join(b.get("text", "") for b in bagian if not b.get("thought")).strip()
    if not teks:
        raise RuntimeError(f"jawaban kosong (finishReason={kandidat[0].get('finishReason')})")
    return teks


def _coba_model(kunci: str, nama: str, level: str, system: str, contents: list[dict], batas: float) -> str:
    """Satu model: coba dengan tingkat berpikir yang diminta, lalu tanpa pengaturan itu kalau ditolak."""
    urutan = [level, "off"] if level not in ("", "off") else ["off"]
    for lv in urutan:
        try:
            return _panggil(kunci, nama, lv, system, contents, batas)
        except _SalahBerpikir:
            continue
    raise RuntimeError("tingkat berpikir ditolak model")


def minta_balasan(system: str, pesan: list[dict]) -> str:
    global model_terakhir, gagal_terakhir

    kunci = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not kunci:
        raise KlienTidakTersedia("GEMINI_API_KEY belum diisi di .env.gemini")

    contents = _susun_contents(pesan)
    if not contents:
        raise ValueError("Tidak ada pesan untuk dibalas")

    # Tempelkan arahan bahasa sesuai gaya pesan terakhir pengguna (berlaku juga untuk jalur krisis).
    kode_bahasa = deteksi_bahasa(pesan)
    system = system + "\n\n" + arahan_bahasa(kode_bahasa)
    log.info("Bahasa terdeteksi: %s", kode_bahasa)

    # Total waktu harus lebih kecil dari batas tunggu di aplikasi (api.ts: 25 detik untuk chat).
    anggaran = float(os.getenv("GEMINI_BUDGET") or 20)
    per_percobaan = float(os.getenv("GEMINI_TIMEOUT") or 6)
    jeda = float(os.getenv("GEMINI_HEDGE") or 2.5)

    antrean = _urutan_model()
    berjalan: dict[cf.Future, str] = {}
    gagal: list[str] = []
    gagal_terakhir = gagal
    mulai = time.monotonic()

    def luncurkan() -> None:
        nama, level = antrean.pop(0)
        sisa = anggaran - (time.monotonic() - mulai)
        batas = max(1.5, min(per_percobaan, sisa))
        berjalan[_pool.submit(_coba_model, kunci, nama, level, system, contents, batas)] = nama

    while True:
        if not berjalan:
            if not antrean:
                break
            luncurkan()

        sisa = anggaran - (time.monotonic() - mulai)
        if sisa <= 0:
            break

        selesai, _ = cf.wait(list(berjalan), timeout=min(jeda, sisa), return_when=cf.FIRST_COMPLETED)

        if not selesai:
            # Belum ada jawaban dalam beberapa detik: jalankan model berikutnya sebagai pembanding.
            if antrean:
                luncurkan()
            continue

        for fut in selesai:
            nama = berjalan.pop(fut)
            try:
                teks = fut.result()
            except Exception as e:
                alasan = str(e)
                gagal.append(f"{nama}: {alasan}")
                _tandai_gagal(nama, alasan)
                continue

            _cooldown.pop(nama, None)
            model_terakhir = nama
            durasi = time.monotonic() - mulai
            if gagal or durasi > 5:
                log.warning("Gemini menjawab lewat %s dalam %.1f dtk. Yang gagal: %s",
                            nama, durasi, " | ".join(gagal) or "-")
            else:
                log.info("Gemini menjawab lewat %s dalam %.1f dtk", nama, durasi)
            return teks

        # Ada yang gagal: langsung jalankan model berikutnya tanpa menunggu.
        if antrean:
            luncurkan()

    raise RuntimeError("Semua model Gemini gagal atau waktu habis -> " + " | ".join(gagal or ["tanpa jawaban"]))