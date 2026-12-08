from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.routers import (
    admin,
    auth,
    curhat,
    deteksi,
    hobi,
    jurnal,
    mood,
    notifikasi,
    rekomendasi,
    riwayat_mood,
)
from app.scheduler import hentikan_scheduler, mulai_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: pastikan folder static ada & nyalakan scheduler background job
    Path("static/profil").mkdir(parents=True, exist_ok=True)
    mulai_scheduler()
    yield
    # Shutdown: matikan scheduler dengan rapi
    hentikan_scheduler()


app = FastAPI(title="MoodPal API", version="0.9.0", lifespan=lifespan)

# Mount folder static agar foto profil bisa diakses via URL /static/...
Path("static/profil").mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

# CORS Middleware agar aplikasi mobile / frontend web bisa mengakses API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(hobi.router)
app.include_router(mood.router)
app.include_router(deteksi.router)
app.include_router(curhat.router)
app.include_router(rekomendasi.router)
app.include_router(riwayat_mood.router)
app.include_router(jurnal.router)
app.include_router(notifikasi.router)
app.include_router(admin.router)


@app.get("/health", tags=["Sistem"])
def health():
    return {"status": "ok"}