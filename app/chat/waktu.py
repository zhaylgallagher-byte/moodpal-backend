from datetime import datetime


def waktu_ini() -> str:
    jam = datetime.now().hour
    if 4 <= jam < 11:
        return "pagi ini"
    if 11 <= jam < 15:
        return "siang ini"
    if 15 <= jam < 19:
        return "sore ini"
    return "malam ini"