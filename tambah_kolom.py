import sqlite3

conn = sqlite3.connect("moodpal.db")
try:
    conn.execute("ALTER TABLE pengguna ADD COLUMN notifikasi_aktif BOOLEAN NOT NULL DEFAULT 1")
    conn.commit()
    print("Berhasil menambahkan kolom notifikasi_aktif")
except sqlite3.OperationalError as e:
    if "duplicate column" in str(e):
        print("Kolom sudah ada, tidak perlu ditambah lagi")
    else:
        raise
conn.close()