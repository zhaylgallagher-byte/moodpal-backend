"""Layanan bisnis untuk pengelolaan token perangkat dan notifikasi pengguna."""
from datetime import datetime
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import JenisNotifikasi, Notifikasi, Pengguna, PerangkatToken, StatusKirim, utcnow


class NotifikasiTidakDitemukan(Exception):
    pass


def simpan_atau_perbarui_token(
    db: Session,
    user: Pengguna,
    token: str,
    platform: str = "android",
) -> PerangkatToken:
    """Menyimpan token perangkat baru atau memperbarui kepemilikan/waktu aktif token."""
    token = token.strip()
    platform = platform.lower().strip() or "android"

    perangkat = db.scalar(select(PerangkatToken).where(PerangkatToken.token == token))
    if perangkat:
        perangkat.pengguna_id = user.id
        perangkat.platform = platform
        perangkat.diperbarui_pada = utcnow()
    else:
        perangkat = PerangkatToken(
            pengguna_id=user.id,
            token=token,
            platform=platform,
            dibuat_pada=utcnow(),
            diperbarui_pada=utcnow(),
        )
        db.add(perangkat)

    db.commit()
    db.refresh(perangkat)
    return perangkat


def hapus_token_perangkat(db: Session, user: Pengguna, token: str) -> bool:
    """Menghapus token perangkat saat pengguna logout atau unregister token."""
    perangkat = db.scalar(
        select(PerangkatToken).where(
            PerangkatToken.pengguna_id == user.id,
            PerangkatToken.token == token.strip(),
        )
    )
    if not perangkat:
        return False
    db.delete(perangkat)
    db.commit()
    return True


def set_notifikasi_aktif(db: Session, user: Pengguna, aktif: bool) -> Pengguna:
    """Saklar utama: pengguna bisa mematikan semua notifikasi MoodPal kapan saja."""
    user.notifikasi_aktif = aktif
    db.commit()
    db.refresh(user)
    return user


def buat_notifikasi(
    db: Session,
    pengguna_id: int,
    judul: str,
    isi: str,
    jenis: JenisNotifikasi = JenisNotifikasi.harian,
    status_kirim: StatusKirim = StatusKirim.menunggu,
    dikirim_pada: datetime | None = None,
) -> Notifikasi:
    """Membuat entri notifikasi baru untuk pengguna."""
    notif = Notifikasi(
        pengguna_id=pengguna_id,
        jenis=jenis,
        judul=judul,
        isi=isi,
        status_kirim=status_kirim,
        dikirim_pada=dikirim_pada,
        dibuat_pada=utcnow(),
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


def daftar_notifikasi(
    db: Session,
    user: Pengguna,
    limit: int = 20,
    offset: int = 0,
    hanya_belum_dibaca: bool = False,
) -> tuple[list[Notifikasi], int, int]:
    """Mengambil daftar notifikasi pengguna dengan pagination dan jumlah belum dibaca."""
    stmt = select(Notifikasi).where(Notifikasi.pengguna_id == user.id)
    if hanya_belum_dibaca:
        stmt = stmt.where(Notifikasi.sudah_dibaca == False)  # noqa: E712

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = list(
        db.scalars(
            stmt.order_by(Notifikasi.dibuat_pada.desc())
            .limit(limit)
            .offset(offset)
        )
    )

    total_belum_dibaca = (
        db.scalar(
            select(func.count())
            .select_from(Notifikasi)
            .where(Notifikasi.pengguna_id == user.id, Notifikasi.sudah_dibaca == False)  # noqa: E712
        )
        or 0
    )

    return items, total, total_belum_dibaca


def tandai_dibaca(db: Session, user: Pengguna, notifikasi_id: int) -> Notifikasi:
    """Menandai satu notifikasi sebagai telah dibaca."""
    notif = db.scalar(
        select(Notifikasi).where(
            Notifikasi.id == notifikasi_id,
            Notifikasi.pengguna_id == user.id,
        )
    )
    if not notif:
        raise NotifikasiTidakDitemukan("Notifikasi tidak ditemukan")

    notif.sudah_dibaca = True
    db.commit()
    db.refresh(notif)
    return notif


def tandai_semua_dibaca(db: Session, user: Pengguna) -> int:
    """Menandai seluruh notifikasi pengguna sebagai telah dibaca."""
    notifikasi_list = list(
        db.scalars(
            select(Notifikasi).where(
                Notifikasi.pengguna_id == user.id,
                Notifikasi.sudah_dibaca == False,  # noqa: E712
            )
        )
    )
    for n in notifikasi_list:
        n.sudah_dibaca = True
    db.commit()
    return len(notifikasi_list)


def kirim_notifikasi_ke_pengguna(
    db: Session,
    pengguna_id: int,
    judul: str,
    isi: str,
    jenis: JenisNotifikasi = JenisNotifikasi.harian,
    lewati_jika_nonaktif: bool = True,
) -> Notifikasi | None:
    """Membuat entri notifikasi dan mengirim push ke semua perangkat aktif pengguna.

    Mengembalikan None (tanpa membuat entri apa pun) kalau pengguna sudah mematikan
    notifikasi dan lewati_jika_nonaktif=True. Dipakai saat pengiriman massal terjadwal;
    set False untuk aksi yang memang diminta pengguna sendiri.
    """
    from app.fcm_klien import kirim_fcm_banyak

    if lewati_jika_nonaktif:
        aktif = db.scalar(select(Pengguna.notifikasi_aktif).where(Pengguna.id == pengguna_id))
        if aktif is False:
            return None

    tokens = list(
        db.scalars(
            select(PerangkatToken.token).where(PerangkatToken.pengguna_id == pengguna_id)
        )
    )

    notif = buat_notifikasi(
        db=db,
        pengguna_id=pengguna_id,
        judul=judul,
        isi=isi,
        jenis=jenis,
        status_kirim=StatusKirim.menunggu,
    )

    if not tokens:
        # Pengguna belum mendaftarkan perangkat: entri tetap tersimpan, tapi TIDAK ditandai
        # "terkirim", karena memang belum terkirim ke mana pun.
        notif.status_kirim = StatusKirim.tidak_ada_perangkat
        db.commit()
        db.refresh(notif)
        return notif

    sukses_count, gagal_count = kirim_fcm_banyak(
        tokens=tokens,
        judul=judul,
        isi=isi,
        data={"notifikasi_id": str(notif.id), "jenis": jenis.value},
    )
    if sukses_count > 0:
        notif.status_kirim = StatusKirim.terkirim
        notif.dikirim_pada = utcnow()
    else:
        notif.status_kirim = StatusKirim.gagal
        notif.jumlah_percobaan = (notif.jumlah_percobaan or 0) + 1

    db.commit()
    db.refresh(notif)
    return notif