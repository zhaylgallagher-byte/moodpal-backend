from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


_url = get_settings().database_url
_pakai_sqlite = _url.startswith("sqlite")

engine = create_engine(
    _url,
    pool_pre_ping=True,
    # SQLite: izinkan dipakai lintas thread (FastAPI memakai thread pool)
    connect_args={"check_same_thread": False} if _pakai_sqlite else {},
)

if _pakai_sqlite:

    @event.listens_for(engine, "connect")
    def _aktifkan_foreign_key(dbapi_conn, _record):
        # SQLite tidak menegakkan foreign key kecuali diminta, padahal MySQL menegakkannya.
        kursor = dbapi_conn.cursor()
        kursor.execute("PRAGMA foreign_keys=ON")
        kursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()