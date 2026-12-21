"""Fixtures comunes. Los tests que necesitan base de datos usan `db`: una BD propia
(`<POSTGRES_DB>_test`, en el mismo servidor) que se crea si no existe y se vacía tras cada test.
Nunca se toca la BD de la aplicación."""

from collections.abc import AsyncIterator

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  (registra todos los modelos en Base.metadata)
from app.core.config import settings
from app.models.base import Base

TEST_DB = f"{settings.postgres_db}_test"
TEST_DB_URL = settings.database_url.rsplit("/", 1)[0] + f"/{TEST_DB}"
# El esquema se rehace desde los modelos una vez por sesión de tests: `create_all` no añade las
# columnas nuevas a tablas que ya existen en una BD de pruebas de una sesión anterior.
_schema_rebuilt = False


async def _ensure_test_database() -> None:
    conn = await asyncpg.connect(
        user=settings.postgres_user,
        password=settings.postgres_password,
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await conn.close()


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    global _schema_rebuilt
    assert TEST_DB.endswith("_test"), "Los tests solo pueden usar una BD de pruebas"
    await _ensure_test_database()
    engine = create_async_engine(TEST_DB_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        if not _schema_rebuilt:
            # Se borra el esquema entero y no con `drop_all`: los modelos actuales no saben borrar
            # lo que dejó una versión anterior (p. ej. una clave que ya no existe).
            await conn.execute(text("DROP SCHEMA public CASCADE"))
            await conn.execute(text("CREATE SCHEMA public"))
            _schema_rebuilt = True
        await conn.run_sync(Base.metadata.create_all)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            yield session
    finally:
        tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        async with engine.begin() as conn:
            await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
        await engine.dispose()
