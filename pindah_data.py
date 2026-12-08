"""Salin semua data dari SQLite (moodpal_cadangan.db) ke database online (Postgres)."""
import os, sys
from sqlalchemy import MetaData, create_engine, text

DST = os.environ.get("DATABASE_URL")
if not DST or DST.startswith("sqlite"):
    sys.exit("Isi dulu $env:DATABASE_URL dengan URL Neon")

src, dst = create_engine("sqlite:///moodpal_cadangan.db"), create_engine(DST, pool_pre_ping=True)
ms, md = MetaData(), MetaData()
ms.reflect(bind=src)
md.reflect(bind=dst)

hilang = [t.name for t in ms.sorted_tables if t.name not in md.tables]
if hilang:
    sys.exit(f"Tabel belum ada di database online: {hilang}")
tabel = list(ms.sorted_tables)

with src.connect() as s, dst.begin() as d:
    for t in reversed(tabel):            # kosongkan dulu (tabel anak sebelum induk)
        d.execute(md.tables[t.name].delete())
    for t in tabel:                      # salin (tabel induk sebelum anak)
        rows = [dict(r._mapping) for r in s.execute(t.select())]
        if rows:
            d.execute(md.tables[t.name].insert(), rows)
        print(f"{t.name}: {len(rows)} baris")
    for t in tabel:                      # rapikan penghitung id otomatis
        if "id" in md.tables[t.name].c:
            d.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}','id'), "
                           f"COALESCE((SELECT MAX(id) FROM {t.name}), 1))"))
print("Selesai.")