"""Deteksi mood dari teks (UC005).

Endpoint ini dipakai untuk mencoba model. Alur curhat dan chatbot di langkah
berikutnya memanggil fungsi deteksi() yang sama.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Mood
from app.nlp.predict import ModelBelumAda, deteksi
from app.schemas import MoodOut

router = APIRouter(prefix="/mood", tags=["Mood"], dependencies=[Depends(get_current_user)])


class DeteksiIn(BaseModel):
    teks: str = Field(min_length=3, max_length=2000)


class AlternatifOut(BaseModel):
    mood: str
    peluang: float


class DeteksiOut(BaseModel):
    mood: MoodOut | None
    keyakinan: float
    yakin: bool  # False: model kurang yakin, sebaiknya tanya lanjutan
    alternatif: list[AlternatifOut]
    risiko_krisis: bool  # True: utamakan pesan peduli dan info bantuan, apa pun moodnya


@router.post("/deteksi", response_model=DeteksiOut)
def deteksi_mood(data: DeteksiIn, db: Session = Depends(get_db)):
    try:
        hasil = deteksi(data.teks)
    except ModelBelumAda as e:
        raise HTTPException(503, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))

    mood = db.scalar(select(Mood).where(Mood.nama == hasil.mood))
    return DeteksiOut(
        mood=MoodOut.model_validate(mood) if mood else None,
        keyakinan=hasil.keyakinan,
        yakin=hasil.yakin,
        alternatif=[AlternatifOut(mood=m, peluang=p) for m, p in hasil.alternatif],
        risiko_krisis=hasil.risiko_krisis,
    )