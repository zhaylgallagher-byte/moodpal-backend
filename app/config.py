from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "mysql+pymysql://moodpal:moodpal@localhost:3306/moodpal_db?charset=utf8mb4"
    # Tanpa default: aplikasi sengaja gagal start kalau SECRET_KEY belum diisi.
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 hari

    # Chatbot teman curhat. Kosongkan ANTHROPIC_API_KEY untuk memakai balasan template.
    anthropic_api_key: str | None = None
    chat_model: str = "claude-sonnet-5-5"
    chat_timeout_detik: float = 25.0
    chat_riwayat_maks: int = 10  # jumlah giliran terakhir yang dikirim sebagai konteks

    # Firebase Cloud Messaging (FCM)
    firebase_credentials_path: str | None = None

    # Scheduler Notifikasi Harian (Pagi 07:00, Siang 12:00, Malam 20:00 WITA)
    scheduler_aktif: bool = True
    jam_notifikasi_pagi: int = 7    # 07:00 Pagi (Sapaan pembuka hari)
    menit_notifikasi_pagi: int = 0
    jam_notifikasi_siang: int = 12  # 12:00 Siang (Check-in mood & jeda siang)
    menit_notifikasi_siang: int = 0
    jam_notifikasi_malam: int = 20  # 20:00 Malam (Refleksi hari & evaluasi pola mood)
    menit_notifikasi_malam: int = 0


@lru_cache
def get_settings() -> Settings:
    return Settings()