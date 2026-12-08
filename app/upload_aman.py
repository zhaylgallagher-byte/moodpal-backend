from pathlib import Path
from fastapi import HTTPException, UploadFile

FOLDER_UPLOAD = Path("static/profil")
MAKS_BYTE = 5 * 1024 * 1024


def _kenali_jenis(isi: bytes) -> str | None:
    """Mengenali jenis gambar dari isi file, bukan dari header yang dikirim klien."""
    if isi.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if isi.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if isi[:4] == b"RIFF" and isi[8:12] == b"WEBP":
        return "image/webp"
    return None


async def baca_foto_aman(file: UploadFile) -> tuple[bytes, str]:
    """Validasi foto profil dan kembalikan (bytes_gambar, mime_type) untuk disimpan ke database."""
    isi = await file.read(MAKS_BYTE + 1)
    if len(isi) > MAKS_BYTE:
        raise HTTPException(413, "Ukuran foto maksimal 5 MB")

    jenis = _kenali_jenis(isi)
    if jenis is None:
        raise HTTPException(415, "Hanya file JPG, PNG, atau WEBP yang diizinkan")

    return isi, jenis
