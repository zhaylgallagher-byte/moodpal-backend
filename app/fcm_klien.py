"""Klien dan utilitas pengiriman push notification via Firebase Cloud Messaging (FCM).

Jika kredensial Firebase belum dikonfigurasi atau paket belum terpasang, sistem
berjalan dalam mode simulasi (mock/dry-run) sehingga aplikasi tetap berjalan
tanpa error.
"""
import logging
from pathlib import Path
from app.config import get_settings

log = logging.getLogger(__name__)

_app_firebase = None
_firebase_tersedia = False


def inisialisasi_firebase():
    """Menginisialisasi Firebase Admin SDK jika file service account json ditemukan."""
    global _app_firebase, _firebase_tersedia
    if _app_firebase is not None:
        return _app_firebase

    s = get_settings()
    jalur_kredensial = s.firebase_credentials_path

    if not jalur_kredensial:
        # Coba cari file default di root atau config jika ada
        default_path = Path("firebase-credentials.json")
        if default_path.exists():
            jalur_kredensial = str(default_path)

    if not jalur_kredensial or not Path(jalur_kredensial).exists():
        log.info("Firebase: Kredensial tidak ditemukan (%s). Menggunakan mode simulasi.", jalur_kredensial)
        _firebase_tersedia = False
        return None

    try:
        import firebase_admin
        from firebase_admin import credentials

        cred = credentials.Certificate(jalur_kredensial)
        _app_firebase = firebase_admin.initialize_app(cred)
        _firebase_tersedia = True
        log.info("Firebase Admin SDK berhasil diinisialisasi dari %s", jalur_kredensial)
        return _app_firebase
    except Exception as e:
        log.warning("Gagal menginisialisasi Firebase: %s. Menggunakan mode simulasi.", e)
        _firebase_tersedia = False
        return None


def apakah_firebase_aktif() -> bool:
    """Mengecek apakah Firebase Admin SDK aktif dan siap mengirim."""
    if _app_firebase is None:
        inisialisasi_firebase()
    return _firebase_tersedia


def kirim_fcm_pesan(
    token: str,
    judul: str,
    isi: str,
    data: dict[str, str] | None = None,
) -> tuple[bool, str | None]:
    """Mengirim push notification ke satu token FCM.

    Returns:
        tuple (sukses: bool, message_id_atau_error: str)
    """
    if not apakah_firebase_aktif():
        # Mode simulasi (dry run / local dev)
        log.info("[SIMULASI PUSH FCM] Ke: %s | Judul: %s | Isi: %s", token[:15] + "...", judul, isi)
        return True, "simulated-msg-id"

    try:
        from firebase_admin import messaging

        notifikasi = messaging.Notification(
            title=judul,
            body=isi,
        )
        pesan = messaging.Message(
            notification=notifikasi,
            data=data or {},
            token=token,
        )
        response = messaging.send(pesan)
        return True, response
    except Exception as e:
        log.error("Gagal mengirim push FCM ke %s: %s", token[:15] + "...", e)
        return False, str(e)


def kirim_fcm_banyak(
    tokens: list[str],
    judul: str,
    isi: str,
    data: dict[str, str] | None = None,
) -> tuple[int, int]:
    """Mengirim push notification ke banyak token sekaligus.

    Returns:
        tuple (sukses_count: int, gagal_count: int)
    """
    if not tokens:
        return 0, 0

    if not apakah_firebase_aktif():
        log.info("[SIMULASI PUSH FCM] Mengirim ke %d perangkat", len(tokens))
        return len(tokens), 0

    try:
        from firebase_admin import messaging

        notifikasi = messaging.Notification(
            title=judul,
            body=isi,
        )
        pesan = messaging.MulticastMessage(
            notification=notifikasi,
            data=data or {},
            tokens=tokens,
        )
        batch_response = messaging.send_each_for_multicast(pesan)
        return batch_response.success_count, batch_response.failure_count
    except Exception as e:
        log.error("Gagal broadcast push FCM: %s", e)
        return 0, len(tokens)
