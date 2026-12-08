import sqlite3

c = sqlite3.connect('moodpal.db')
for (nama,) in c.execute("select name from sqlite_master where type='table'").fetchall():
    kolom = [r[1] for r in c.execute(f'pragma table_info("{nama}")')]
    jumlah = c.execute(f'select count(*) from "{nama}"').fetchone()[0]
    print(nama, '| baris:', jumlah, '| kolom:', kolom)