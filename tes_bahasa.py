from app.chat import klien
from app.chat.bahasa import deteksi_bahasa
from app.chat.persona import susun_prompt_dasar

contoh = [
    "Pokoknya beta maraghhh",
    "Orang orang ngegosipin beta njirttt",
    "Eh gua hari ini rasanya kessal banget tau",
    "I'm so angry",
    "Aku sedih banget hari ini",
    "Kowe ngerti ora, aku lagi kesel",
]
for t in contoh:
    print(f"{deteksi_bahasa([{'role': 'user', 'content': t}]):8} <- {t}")

print()
riwayat = [
    {"role": "user", "content": "Eh gua hari ini rasanya kessal banget tau"},
    {"role": "assistant", "content": "Wah, kamu pasti capek banget ya, gimana ceritanya?"},
    {"role": "user", "content": "Orang orang ngegosipin beta njirttt"},
]
print("PAL:", klien.minta_balasan(susun_prompt_dasar([], None), riwayat))
print("MODEL:", klien.model_terakhir, "| GAGAL:", klien.gagal_terakhir or "-")