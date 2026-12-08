import os

os.environ.setdefault("SECRET_KEY", "kunci-rahasia-untuk-test-saja-0123456789abcdef")
os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, get_db
from app.main import app
from app.seed import seed_all


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as s:
        seed_all(s)
        s.commit()

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        c.Session = Session  # supaya test bisa mengisi/mengecek database langsung
        yield c
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture()
def db(client):
    """Memberikan sesi database yang sama dengan yang dipakai client."""
    with client.Session() as s:
        yield s


@pytest.fixture()
def auth_headers(client):
    """Daftarkan user baru lalu kembalikan Authorization header JWT-nya."""
    resp = client.post("/auth/register", json={
        "nama": "User Test",
        "email": "test.fixture@example.com",
        "password": "rahasia123",
    })
    assert resp.status_code == 201, f"Gagal daftar fixture: {resp.text}"
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
