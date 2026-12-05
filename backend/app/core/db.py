from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def _engine_for(db_url: str):
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    return create_engine(db_url, connect_args=connect_args, future=True)


def get_engine():
    return _engine_for(get_settings().db_url)


def _session_factory() -> sessionmaker:
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    # Import models so they register on Base.metadata before create_all.
    from app.core import models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())


def get_db():
    db = _session_factory()()
    try:
        yield db
    finally:
        db.close()
