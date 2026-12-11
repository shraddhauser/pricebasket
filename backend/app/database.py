"""Database engine, session factory and the get_db dependency.

The same SQLAlchemy models work on SQLite (local) and PostgreSQL (Supabase);
only DATABASE_URL changes.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    # SQLite connections are used from several threads by FastAPI, so this check is disabled.
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    # Supabase/Render give "postgres://" URLs; SQLAlchemy needs "postgresql://".
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url in ("sqlite://", "sqlite:///:memory:"):
        # In-memory DB (tests): every session must share the same single connection.
        return create_engine(url, connect_args=connect_args, poolclass=StaticPool)
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True)


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables() -> None:
    """Create all tables (Alembic migrations are listed as future work)."""
    from app import models  # noqa: F401  (registers the models on Base)

    Base.metadata.create_all(bind=engine)
