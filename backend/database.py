from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from .config import settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str | None):
    if not url:
        return None
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False}, future=True)
    # Serverless functions open short-lived connections; use the provider's pooler URL
    # and let it do the pooling.
    return create_engine(url, poolclass=NullPool, pool_pre_ping=True, future=True)


engine = make_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False) if engine else None


def get_db() -> Iterator[Session]:
    if SessionLocal is None:
        from fastapi import HTTPException
        raise HTTPException(503, "Storage is not configured on this deployment.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
