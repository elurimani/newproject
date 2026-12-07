import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./enlango.db")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
DEV_MODE = os.getenv("DEV_MODE", "true").lower() == "true"
ADMIN_MOBILES = [m.strip() for m in os.getenv("ADMIN_MOBILES", "").split(",") if m.strip()]

kw = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **kw)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
