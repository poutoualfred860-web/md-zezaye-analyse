import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

url = os.getenv("DATABASE_URL", "sqlite:///./zezaye.db")
if url.startswith("postgres://"):
    url = url.replace("postgres://", "postgresql://", 1)

options = {"check_same_thread": False} if url.startswith("sqlite") else {}
engine = create_engine(url, connect_args=options, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
