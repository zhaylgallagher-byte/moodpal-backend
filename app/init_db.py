"""Buat semua tabel dan isi data awal:  py -m app.init_db"""
from app import models, models_krisis  # noqa: F401  (memastikan semua model terdaftar)
from app.database import Base, SessionLocal, engine
from app.seed import seed_all
from app.seed_tambahan import seed_tambahan


def main() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_all(db)
        baru = seed_tambahan(db)
        db.commit()
    print(f"Tabel dibuat dan data awal terisi. Aktivitas tambahan baru: {baru}.")


if __name__ == "__main__":
    main()