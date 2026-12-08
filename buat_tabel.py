from app import models, models_krisis  # noqa: F401
from app.database import Base, engine

Base.metadata.create_all(engine)
print("Tabel dibuat:", len(Base.metadata.tables))