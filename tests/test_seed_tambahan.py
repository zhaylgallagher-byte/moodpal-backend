from sqlalchemy import func, select

from app.models import Aktivitas, Hobi, Mood
from app.seed_tambahan import AKTIVITAS_TAMBAHAN, seed_tambahan


def test_seed_tambahan_menambah_lalu_idempoten(client):
    with client.Session() as db:
        sebelum = db.scalar(select(func.count()).select_from(Aktivitas))

        baru = seed_tambahan(db)
        db.commit()
        assert baru == len(AKTIVITAS_TAMBAHAN)
        assert db.scalar(select(func.count()).select_from(Aktivitas)) == sebelum + baru

        assert seed_tambahan(db) == 0  # dijalankan lagi: tidak ada yang ganda


def test_setelah_tambahan_setiap_hobi_tetap_lengkap_untuk_semua_mood(client):
    with client.Session() as db:
        seed_tambahan(db)
        db.commit()
        semua_mood = set(db.scalars(select(Mood.nama)))
        for hobi in db.scalars(select(Hobi)):
            tercakup = {m.nama for a in hobi.aktivitas for m in a.mood}
            assert tercakup == semua_mood, f"Hobi '{hobi.nama}' belum lengkap"