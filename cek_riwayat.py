import sqlite3

c = sqlite3.connect('moodpal.db')
print("Per pengguna dan tanggal:")
for r in c.execute(
    "select pengguna_id, substr(dicatat_pada,1,10) as tgl, count(*) "
    "from riwayat_mood group by 1,2 order by 1,2"
):
    print(r)
print("Nilai kolom sumber:", c.execute("select distinct sumber from riwayat_mood").fetchall())
print("Contoh dicatat_pada:", c.execute("select dicatat_pada from riwayat_mood limit 2").fetchall())
print("Pengguna:", c.execute("select id, nama, email from pengguna").fetchall())