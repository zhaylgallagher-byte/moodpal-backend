import sqlite3
from datetime import datetime, timedelta

PENGGUNA_ID = 7  # Lara
c = sqlite3.connect('moodpal.db')

mood = {nama: id_ for id_, nama in c.execute("select id, nama from mood")}
print("Mood tersedia:", mood)

# (hari ke belakang, nama mood)
data = [
    (6, 'sedih'), (6, 'cemas'),
    (5, 'lelah'), (5, 'netral'),
    (4, 'netral'), (4, 'senang'),
    (3, 'senang'), (3, 'senang'),
    (2, 'cemas'), (2, 'lelah'),
    (1, 'netral'), (1, 'senang'),
]

sekarang = datetime.utcnow().replace(hour=4, minute=0, second=0, microsecond=0)
for i, (hari, nama) in enumerate(data):
    if nama not in mood:
        print("Lewati, mood tidak ada:", nama)
        continue
    waktu = sekarang - timedelta(days=hari) + timedelta(minutes=i)
    c.execute(
        "insert into riwayat_mood (pengguna_id, mood_id, sumber, catatan, dicatat_pada) values (?,?,?,?,?)",
        (PENGGUNA_ID, mood[nama], 'manual', 'DATA_CONTOH_DEMO', waktu.strftime('%Y-%m-%d %H:%M:%S.%f')),
    )
c.commit()
print("Selesai.")