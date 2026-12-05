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

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_columns(engine)


def _ensure_sqlite_columns(engine) -> None:
    """Add columns introduced after initial create_all (SQLite has no
    ALTER-less migrations; keep this tiny and explicit)."""
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(plans)")}
        if "synced_until" not in cols:
            conn.exec_driver_sql("ALTER TABLE plans ADD COLUMN synced_until DATE")
        fb_cols = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(coach_feedback)")}
        if "coach_sub_message" not in fb_cols:
            conn.exec_driver_sql(
                "ALTER TABLE coach_feedback ADD COLUMN coach_sub_message TEXT DEFAULT ''"
            )


def get_db():
    db = _session_factory()()
    try:
        yield db
    finally:
        db.close()
