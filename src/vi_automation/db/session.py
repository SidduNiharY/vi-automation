"""Sync and async SQLAlchemy 2 engine/session helpers for SQLite tests & Postgres 18."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from vi_automation.db.models import Base

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

_ROLE_SECRET_MAP: dict[str, str] = {
    "postgres": "pg_super_pw",
    "vi_migrator": "pg_migrator_pw",
    "vi_app": "pg_app_pw",
    "vi_publisher": "pg_pub_pw",
    "vi_bot": "pg_bot_pw",
    "vi_ro": "pg_ro_pw",
}


def read_docker_secret(secret_name: str, secrets_dir: str | Path | None = None) -> str | None:
    """Read a single-line Docker secret enforcing 0600 permissions and non-symlink safety."""
    base = Path(secrets_dir or os.environ.get("VI_SECRETS_DIR", "/run/secrets"))
    path = base / secret_name
    try:
        if not path.exists() or path.is_symlink() or not path.is_file():
            return None
        st = path.stat()
        if (st.st_mode & 0o077) != 0:
            return None
        val = path.read_text(encoding="utf-8").strip()
        return val or None
    except OSError:
        return None


def build_database_url_from_env(*, driver: str = "postgresql+psycopg") -> str | None:
    """Build a SQLAlchemy database URL from VI_DATABASE_URL or VI_DB_* + Docker secrets."""
    explicit = os.environ.get("VI_DATABASE_URL", "").strip()
    if explicit:
        return explicit

    host = os.environ.get("VI_DB_HOST", "").strip()
    if not host:
        return None
    db_name = os.environ.get("VI_DB_NAME", "vi_automation").strip()
    user = os.environ.get("VI_DB_USER", "vi_app").strip()
    port = int(os.environ.get("VI_DB_PORT", "5432"))
    secret_name = _ROLE_SECRET_MAP.get(user, "pg_app_pw")
    password = os.environ.get("VI_DB_PASSWORD", "").strip() or read_docker_secret(secret_name)
    url = URL.create(
        drivername=driver,
        username=user,
        password=password,
        host=host,
        port=port,
        database=db_name,
    )
    return url.render_as_string(hide_password=False)


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_sync_engine(database_url: str = "sqlite:///:memory:", *, echo: bool = False) -> Engine:
    """Create a sync SQLAlchemy engine compatible with SQLite in-memory and Postgres."""
    kwargs: dict[str, Any] = {"echo": echo, "future": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_pre_ping"] = True

    engine = create_engine(database_url, **kwargs)
    if database_url.startswith("sqlite"):
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def create_async_db_engine(database_url: str, *, echo: bool = False) -> AsyncEngine:
    """Create an async SQLAlchemy engine (e.g., postgresql+psycopg:// or sqlite+aiosqlite://)."""
    from sqlalchemy.ext.asyncio import create_async_engine

    kwargs: dict[str, Any] = {"echo": echo}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_pre_ping"] = True

    engine = create_async_engine(database_url, **kwargs)
    if database_url.startswith("sqlite"):
        event.listen(engine.sync_engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def init_db_schema(engine: Engine) -> None:
    """Create all ORM tables on the given sync engine (ideal for SQLite unit tests)."""
    Base.metadata.create_all(bind=engine)


class DatabaseManager:
    """Lifecycle wrapper providing sync and optional async sessions."""

    def __init__(self, database_url: str = "sqlite:///:memory:", *, echo: bool = False) -> None:
        self.database_url = database_url
        self.engine = create_sync_engine(database_url, echo=echo)
        self._session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )
        self._async_engine: AsyncEngine | None = None
        self._async_session_factory: async_sessionmaker[AsyncSession] | None = None

    def create_all(self) -> None:
        """Create all declarative tables directly (for local/in-memory testing)."""
        init_db_schema(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Yield a transactional sync session that commits on clean exit."""
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def configure_async(self, async_database_url: str, *, echo: bool = False) -> AsyncEngine:
        """Initialize an async engine and session factory for production async workers."""
        from sqlalchemy.ext.asyncio import async_sessionmaker

        self._async_engine = create_async_db_engine(async_database_url, echo=echo)
        self._async_session_factory = async_sessionmaker(
            bind=self._async_engine,
            autoflush=False,
            expire_on_commit=False,
        )
        return self._async_engine

    @asynccontextmanager
    async def async_session(self) -> AsyncIterator[AsyncSession]:
        """Yield a transactional async session (requires configure_async)."""
        if self._async_session_factory is None:
            raise RuntimeError("Async engine not configured; call configure_async() first")
        async with self._async_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    def dispose(self) -> None:
        """Close sync connection pools."""
        self.engine.dispose()

    async def dispose_async(self) -> None:
        """Close async connection pools if initialized."""
        if self._async_engine is not None:
            await self._async_engine.dispose()
