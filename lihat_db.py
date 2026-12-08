import sqlite3

c = sqlite3.connect("moodpal.db")
tabel = [r[0] for r in c.execute(
    "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]

print("== JUMLAH BARIS TIAP TABEL ==")
for t in tabel:
    print(f"{t:20} {c.execute(f'select count(*) from {t}').fetchone()[0]}")

print("\n== 5 CURHATAN TERAKHIR ==")
for r in c.execute("select id, sesi_id, substr(teks, 1, 45), mood_id from curhatan order by id desc limit 5"):
    print(r)

print("\n== TITIK MOOD TERAKHIR ==")
for r in c.execute("select r.id, m.nama, r.sumber, r.dicatat_pada from riwayat_mood r join mood m on m.id = r.mood_id order by r.id desc limit 5"):
    print(r)

print("\n== KEJADIAN KRISIS (tanpa isi curhat) ==")
for r in c.execute("select id, pengguna_id, curhatan_id, dicatat_pada from kejadian_krisis order by id desc limit 5"):
    print(r)