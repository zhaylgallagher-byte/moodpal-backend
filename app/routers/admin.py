"""Kelola data oleh Administrator (UC010): hobi, mood, dan aktivitas."""
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role
from app.models import (
    Aktivitas,
    Curhatan,
    Feedback,
    Hobi,
    Jurnal,
    Mood,
    Pengguna,
    Rekomendasi,
    RiwayatMood,
    Role,
    aktivitas_mood,
    pengguna_hobi,
    utcnow,
)
from app.models_krisis import KejadianKrisis
from app.schemas import (
    AktivitasIn,
    AktivitasList,
    AktivitasOut,
    HobiIn,
    HobiOut,
    MoodIn,
    MoodOut,
)

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(require_role(Role.admin))],
)


def _ada(db: Session, stmt) -> bool:
    return bool(db.scalar(stmt))


def _hitung(model_atau_tabel, kondisi):
    return select(func.count()).select_from(model_atau_tabel).where(kondisi)


# --- hobi --------------------------------------------------------------------
@router.post("/hobi", response_model=HobiOut, status_code=201)
def tambah_hobi(data: HobiIn, db: Session = Depends(get_db)):
    if _ada(db, select(Hobi.id).where(func.lower(Hobi.nama) == data.nama.lower())):
        raise HTTPException(409, "Nama hobi sudah ada")
    hobi = Hobi(nama=data.nama)
    db.add(hobi)
    db.commit()
    return hobi


@router.put("/hobi/{hobi_id}", response_model=HobiOut)
def ubah_hobi(hobi_id: int, data: HobiIn, db: Session = Depends(get_db)):
    hobi = db.get(Hobi, hobi_id)
    if hobi is None:
        raise HTTPException(404, "Hobi tidak ditemukan")
    kembar = select(Hobi.id).where(func.lower(Hobi.nama) == data.nama.lower(), Hobi.id != hobi_id)
    if _ada(db, kembar):
        raise HTTPException(409, "Nama hobi sudah ada")
    hobi.nama = data.nama
    db.commit()
    return hobi


@router.delete("/hobi/{hobi_id}", status_code=204)
def hapus_hobi(hobi_id: int, db: Session = Depends(get_db)):
    hobi = db.get(Hobi, hobi_id)
    if hobi is None:
        raise HTTPException(404, "Hobi tidak ditemukan")
    dipakai = _ada(db, _hitung(Aktivitas, Aktivitas.hobi_id == hobi_id)) or _ada(
        db, _hitung(pengguna_hobi, pengguna_hobi.c.hobi_id == hobi_id)
    )
    if dipakai:
        raise HTTPException(409, "Hobi masih dipakai oleh aktivitas atau pengguna, tidak bisa dihapus")
    db.delete(hobi)
    db.commit()


# --- mood --------------------------------------------------------------------
@router.post("/mood", response_model=MoodOut, status_code=201)
def tambah_mood(data: MoodIn, db: Session = Depends(get_db)):
    if _ada(db, select(Mood.id).where(func.lower(Mood.nama) == data.nama)):
        raise HTTPException(409, "Nama mood sudah ada")
    mood = Mood(nama=data.nama, skor=data.skor, deskripsi=data.deskripsi)
    db.add(mood)
    db.commit()
    return mood


@router.put("/mood/{mood_id}", response_model=MoodOut)
def ubah_mood(mood_id: int, data: MoodIn, db: Session = Depends(get_db)):
    """Hati-hati: nama mood harus tetap sama dengan label di model deteksi mood."""
    mood = db.get(Mood, mood_id)
    if mood is None:
        raise HTTPException(404, "Mood tidak ditemukan")
    kembar = select(Mood.id).where(func.lower(Mood.nama) == data.nama, Mood.id != mood_id)
    if _ada(db, kembar):
        raise HTTPException(409, "Nama mood sudah ada")
    mood.nama, mood.skor, mood.deskripsi = data.nama, data.skor, data.deskripsi
    db.commit()
    return mood


@router.delete("/mood/{mood_id}", status_code=204)
def hapus_mood(mood_id: int, db: Session = Depends(get_db)):
    mood = db.get(Mood, mood_id)
    if mood is None:
        raise HTTPException(404, "Mood tidak ditemukan")
    pemakai = [
        _hitung(RiwayatMood, RiwayatMood.mood_id == mood_id),
        _hitung(Curhatan, Curhatan.mood_id == mood_id),
        _hitung(Jurnal, Jurnal.mood_id == mood_id),
        _hitung(Rekomendasi, Rekomendasi.mood_id == mood_id),
        _hitung(aktivitas_mood, aktivitas_mood.c.mood_id == mood_id),
    ]
    if any(_ada(db, q) for q in pemakai):
        raise HTTPException(409, "Mood masih dipakai (riwayat atau aktivitas), tidak bisa dihapus")
    db.delete(mood)
    db.commit()


# --- aktivitas ---------------------------------------------------------------
def _hobi_atau_422(db: Session, hobi_id: int) -> Hobi:
    hobi = db.get(Hobi, hobi_id)
    if hobi is None:
        raise HTTPException(422, "Hobi tidak ditemukan")
    return hobi


def _mood_atau_422(db: Session, mood_ids: list[int]) -> list[Mood]:
    ids = set(mood_ids)
    moods = list(db.scalars(select(Mood).where(Mood.id.in_(ids))))
    if len(moods) != len(ids):
        raise HTTPException(422, "Ada mood yang tidak valid")
    return moods


def _kembar(db: Session, hobi_id: int, judul: str, kecuali_id: int | None = None) -> bool:
    stmt = select(Aktivitas.id).where(
        Aktivitas.hobi_id == hobi_id, func.lower(Aktivitas.judul) == judul.lower()
    )
    if kecuali_id is not None:
        stmt = stmt.where(Aktivitas.id != kecuali_id)
    return _ada(db, stmt)


@router.get("/aktivitas", response_model=AktivitasList)
def daftar_aktivitas(
    hobi_id: int | None = None,
    mood_id: int | None = None,
    aktif: bool | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = select(Aktivitas)
    if hobi_id is not None:
        stmt = stmt.where(Aktivitas.hobi_id == hobi_id)
    if mood_id is not None:
        stmt = stmt.where(Aktivitas.mood.any(Mood.id == mood_id))
    if aktif is not None:
        stmt = stmt.where(Aktivitas.aktif == aktif)
    if q:
        stmt = stmt.where(Aktivitas.judul.ilike(f"%{q}%"))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = list(db.scalars(stmt.order_by(Aktivitas.id).limit(limit).offset(offset)))
    return {"total": total, "items": items}


@router.get("/aktivitas/{aktivitas_id}", response_model=AktivitasOut)
def detail_aktivitas(aktivitas_id: int, db: Session = Depends(get_db)):
    a = db.get(Aktivitas, aktivitas_id)
    if a is None:
        raise HTTPException(404, "Aktivitas tidak ditemukan")
    return a


@router.post("/aktivitas", response_model=AktivitasOut, status_code=201)
def tambah_aktivitas(data: AktivitasIn, db: Session = Depends(get_db)):
    hobi = _hobi_atau_422(db, data.hobi_id)
    moods = _mood_atau_422(db, data.mood_ids)
    if _kembar(db, data.hobi_id, data.judul):
        raise HTTPException(409, "Aktivitas dengan judul itu sudah ada di hobi tersebut")
    a = Aktivitas(hobi=hobi, judul=data.judul, deskripsi=data.deskripsi, aktif=data.aktif, mood=moods)
    db.add(a)
    db.commit()
    return a


@router.put("/aktivitas/{aktivitas_id}", response_model=AktivitasOut)
def ubah_aktivitas(aktivitas_id: int, data: AktivitasIn, db: Session = Depends(get_db)):
    a = db.get(Aktivitas, aktivitas_id)
    if a is None:
        raise HTTPException(404, "Aktivitas tidak ditemukan")
    hobi = _hobi_atau_422(db, data.hobi_id)
    moods = _mood_atau_422(db, data.mood_ids)
    if _kembar(db, data.hobi_id, data.judul, kecuali_id=aktivitas_id):
        raise HTTPException(409, "Aktivitas dengan judul itu sudah ada di hobi tersebut")
    a.hobi, a.judul, a.deskripsi, a.aktif, a.mood = hobi, data.judul, data.deskripsi, data.aktif, moods
    db.commit()
    return a


@router.delete("/aktivitas/{aktivitas_id}", status_code=204)
def hapus_aktivitas(aktivitas_id: int, db: Session = Depends(get_db)):
    """Aktivitas yang pernah direkomendasikan tidak dihapus (riwayat pengguna ikut hilang);
    nonaktifkan saja lewat PUT dengan aktif=false."""
    a = db.get(Aktivitas, aktivitas_id)
    if a is None:
        raise HTTPException(404, "Aktivitas tidak ditemukan")
    if _ada(db, _hitung(Rekomendasi, Rekomendasi.aktivitas_id == aktivitas_id)):
        raise HTTPException(409, "Aktivitas sudah pernah direkomendasikan. Nonaktifkan saja (aktif=false).")
    db.delete(a)
    db.commit()


# --- dashboard & statistik admin --------------------------------------------
class SebaranMood(BaseModel):
    mood: str
    jumlah: int
    persentase: float


class RingkasanDashboardOut(BaseModel):
    total_pengguna: int
    total_pengguna_aktif: int
    total_curhatan: int
    total_jurnal: int
    total_aktivitas: int
    kejadian_krisis_7_hari: int
    total_rekomendasi_diberikan: int
    total_rekomendasi_dipilih: int
    feedback_membantu: int
    feedback_tidak_membantu: int
    sebaran_mood_30_hari: list[SebaranMood]


@router.get("/dashboard", response_model=RingkasanDashboardOut)
def ringkasan_dashboard(db: Session = Depends(get_db)):
    """Mengambil metrik ringkasan agregat untuk tampilan dashboard web administrator."""
    # 1. Metrik Pengguna
    total_user = db.scalar(select(func.count(Pengguna.id)).where(Pengguna.role == Role.user)) or 0
    total_user_aktif = db.scalar(
        select(func.count(Pengguna.id)).where(Pengguna.role == Role.user, Pengguna.aktif == True)  # noqa: E712
    ) or 0

    # 2. Metrik Interaksi (Curhat & Jurnal)
    total_curhat = db.scalar(select(func.count(Curhatan.id))) or 0
    total_jurnal = db.scalar(select(func.count(Jurnal.id))) or 0
    total_aktivitas = db.scalar(select(func.count(Aktivitas.id))) or 0

    # 3. Kejadian Krisis dalam 7 hari terakhir (Peringatan Keselamatan)
    sepekan_lalu = utcnow() - timedelta(days=7)
    krisis_7_hari = db.scalar(
        select(func.count(KejadianKrisis.id)).where(KejadianKrisis.dicatat_pada >= sepekan_lalu)
    ) or 0

    # 4. Efektivitas Rekomendasi & Feedback
    total_rek = db.scalar(select(func.count(Rekomendasi.id))) or 0
    total_dipilih = db.scalar(select(func.count(Rekomendasi.id)).where(Rekomendasi.dipilih == True)) or 0  # noqa: E712
    fb_membantu = db.scalar(select(func.count(Feedback.id)).where(Feedback.membantu == True)) or 0  # noqa: E712
    fb_tidak_membantu = db.scalar(select(func.count(Feedback.id)).where(Feedback.membantu == False)) or 0  # noqa: E712

    # 5. Sebaran Mood 30 Hari Terakhir
    sebulan_lalu = utcnow() - timedelta(days=30)
    mood_rows = list(
        db.execute(
            select(Mood.nama, func.count(RiwayatMood.id))
            .join(Mood, RiwayatMood.mood_id == Mood.id)
            .where(RiwayatMood.dicatat_pada >= sebulan_lalu)
            .group_by(Mood.nama)
        )
    )

    total_mood_30_hari = sum(count for _, count in mood_rows)
    sebaran: list[SebaranMood] = []
    for nama_mood, count in sorted(mood_rows, key=lambda x: -x[1]):
        persen = round((count / total_mood_30_hari) * 100, 1) if total_mood_30_hari > 0 else 0.0
        sebaran.append(SebaranMood(mood=nama_mood, jumlah=count, persentase=persen))

    return RingkasanDashboardOut(
        total_pengguna=total_user,
        total_pengguna_aktif=total_user_aktif,
        total_curhatan=total_curhat,
        total_jurnal=total_jurnal,
        total_aktivitas=total_aktivitas,
        kejadian_krisis_7_hari=krisis_7_hari,
        total_rekomendasi_diberikan=total_rek,
        total_rekomendasi_dipilih=total_dipilih,
        feedback_membantu=fb_membantu,
        feedback_tidak_membantu=fb_tidak_membantu,
        sebaran_mood_30_hari=sebaran,
    )

# --- pantauan semua data (pengguna tanpa sandi, jurnal, curhat, krisis) ------
@router.get("/pengguna")
def daftar_pengguna(db: Session = Depends(get_db)):
    """Daftar seluruh pengguna tanpa mengekspos password_hash."""
    users = list(db.scalars(select(Pengguna).order_by(Pengguna.id.desc())))
    return [
        {
            "id": u.id,
            "nama": u.nama,
            "email": u.email,
            "role": u.role.value,
            "foto_profil": u.foto_profil,
            "aktif": u.aktif,
            "notifikasi_aktif": u.notifikasi_aktif,
            "hobi": [h.nama for h in u.hobi],
            "dibuat_pada": u.dibuat_pada.isoformat() if u.dibuat_pada else None,
        }
        for u in users
    ]


@router.put("/pengguna/{pengguna_id}/status")
def ubah_status_pengguna(pengguna_id: int, aktif: bool, db: Session = Depends(get_db)):
    user = db.get(Pengguna, pengguna_id)
    if user is None:
        raise HTTPException(404, "Pengguna tidak ditemukan")
    if user.role == Role.admin:
        raise HTTPException(400, "Status akun admin tidak bisa dinonaktifkan")
    user.aktif = aktif
    db.commit()
    return {"id": user.id, "aktif": user.aktif}


@router.get("/jurnal")
def semua_jurnal(limit: int = Query(default=50, le=200), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Jurnal, Pengguna.nama, Mood.nama)
        .join(Pengguna, Jurnal.pengguna_id == Pengguna.id)
        .outerjoin(Mood, Jurnal.mood_id == Mood.id)
        .order_by(Jurnal.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": j.id,
            "pengguna": nama_user,
            "judul": j.judul or "(Tanpa Judul)",
            "isi": j.isi,
            "mood": nama_mood or "-",
            "tanggal": str(j.tanggal),
        }
        for j, nama_user, nama_mood in rows
    ]


@router.get("/curhatan")
def semua_curhatan(limit: int = Query(default=50, le=200), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Curhatan, Pengguna.nama, Mood.nama)
        .join(Pengguna, Curhatan.pengguna_id == Pengguna.id)
        .outerjoin(Mood, Curhatan.mood_id == Mood.id)
        .order_by(Curhatan.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": c.id,
            "pengguna": nama_user,
            "sesi_id": c.sesi_id,
            "teks": c.teks,
            "balasan_bot": c.balasan_bot,
            "mood": nama_mood or "-",
            "dibuat_pada": c.dibuat_pada.isoformat() if c.dibuat_pada else None,
        }
        for c, nama_user, nama_mood in rows
    ]


@router.get("/krisis")
def semua_krisis(limit: int = Query(default=50, le=200), db: Session = Depends(get_db)):
    rows = db.execute(
        select(KejadianKrisis, Pengguna.nama, Pengguna.email)
        .join(Pengguna, KejadianKrisis.pengguna_id == Pengguna.id)
        .order_by(KejadianKrisis.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": k.id,
            "pengguna": nama_user,
            "email": email_user,
            "dicatat_pada": k.dicatat_pada.isoformat() if k.dicatat_pada else None,
        }
        for k, nama_user, email_user in rows
    ]
