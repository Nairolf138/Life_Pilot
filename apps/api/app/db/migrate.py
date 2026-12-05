"""Application transactionnelle et journalisée des scripts SQL."""

import asyncio
import hashlib
import sys
from pathlib import Path

import asyncpg
from sqlalchemy.engine import make_url

from app.core.config import get_settings


async def migrate(conn: asyncpg.Connection, database_dir: Path) -> None:
    migrations = sorted((database_dir / "migrations").glob("*.sql"))
    if not migrations or migrations[0].name != "001_initial_schema.sql":
        raise ValueError("Migration initiale introuvable")
    # Le catalogue doit exister avant 002_document_requirements.sql.
    seed = database_dir / "seeds/001_system_categories.sql"
    scripts = [migrations[0], seed, *migrations[1:]]
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(1953202401)")
        journal = await conn.fetchval("SELECT to_regclass('lifepilot_migrations')")
        if journal is None:
            if await conn.fetchval(
                "SELECT EXISTS (SELECT FROM pg_tables"
                " WHERE schemaname = current_schema())"
            ):
                raise ValueError("Schéma existant sans historique de migrations")
            await conn.execute("""
                CREATE TABLE lifepilot_migrations (
                    sequence integer PRIMARY KEY,
                    script text NOT NULL UNIQUE,
                    sha256 text NOT NULL,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
            """)
        history = await conn.fetch(
            "SELECT sequence, script, sha256 FROM lifepilot_migrations"
            " ORDER BY sequence"
        )
        if len(history) > len(scripts):
            raise ValueError("Historique plus récent que les scripts disponibles")
        for sequence, path in enumerate(scripts, start=1):
            content = path.read_bytes()
            name = path.relative_to(database_dir).as_posix()
            digest = hashlib.sha256(content).hexdigest()
            if sequence <= len(history):
                applied = tuple(history[sequence - 1].values())
                if applied != (sequence, name, digest):
                    raise ValueError(
                        f"Historique incompatible à la position {sequence}"
                    )
                continue
            await conn.execute(content.decode("utf-8"))
            await conn.execute(
                "INSERT INTO lifepilot_migrations (sequence, script, sha256)"
                " VALUES ($1, $2, $3)",
                sequence,
                name,
                digest,
            )


async def main(database_dir: Path) -> None:
    url = make_url(get_settings().database_url).set(drivername="postgresql")
    conn = await asyncpg.connect(url.render_as_string(hide_password=False))
    try:
        await migrate(conn, database_dir)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
