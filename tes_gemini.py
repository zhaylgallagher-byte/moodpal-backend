import time

from app.chat import klien
from app.chat.persona import susun_prompt_dasar

sistem = susun_prompt_dasar([], None)
contoh = [
    "I just broke up with my girlfriend and I can't stop crying",
    "Aku kesel banget, kerjaan ora rampung-rampung",
    "Beta capek sekali e, kerja terus tapi sonde ada hasil",
    "wkwk gue gabut parah sih, bingung mau ngapain",
]
for teks in contoh:
    print("USER :", teks)
    mulai = time.time()
    try:
        print("PAL  :", klien.minta_balasan(sistem, [{"role": "user", "content": teks}]))
        print("MODEL:", klien.model_terakhir)
    except Exception as e:
        print("ERROR:", e)
    print("GAGAL:", klien.gagal_terakhir or "-")
    print(f"({time.time() - mulai:.1f} detik)\n")