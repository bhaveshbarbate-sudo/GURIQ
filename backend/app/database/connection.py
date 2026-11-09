from sqlalchemy import create_engine
from app.config import Settings
import os

settings = Settings()
DATABASE_URL = settings.DATABASE_URL


def _make_runtime_engine(url: str) -> object:
    """Create the runtime engine using guriq_app role.

    This engine authenticates as guriq_app (NOBYPASSRLS) for all
    application requests. The role is created by migration 0006.
    """
    import os
    import sys

    # Check for bootstrap mode - runtime should NEVER use bootstrap
    use_bootstrap = os.getenv("ALEMBIC_BOOTSTRAP") == "1"
    if use_bootstrap:
        print(
            "[BOOTSTRAP] WARNING: ALEMBIC_BOOTSTRAP=1 detected in runtime engine creation.",
            file=sys.stderr,
            flush=True,
        )
        print(
            "[BOOTSTRAP] Runtime engine should use guriq_app, not postgres superuser.",
            file=sys.stderr,
            flush=True,
        )
        print(
            "[BOOTSTRAP] This may indicate misconfiguration — verify ALEMBIC_BOOTSTRAP is only set for initial migration.",
            file=sys.stderr,
            flush=True,
        )

    args: dict = {}
    if url.startswith("postgresql"):
        args["sslmode"] = "require"
        args["options"] = "-c statement_timeout=300000"
    # SQLite doesn't support options parameter

    # Replace postgres user with guriq_app for runtime
    runtime_url = url
    if runtime_url.startswith("postgresql://postgres:"):
        runtime_url = runtime_url.replace("postgresql://postgres:", "postgresql://guriq_app:", 1)
    elif runtime_url.startswith("postgresql://postgres@"):
        runtime_url = runtime_url.replace("postgresql://postgres@", "postgresql://guriq_app@", 1)
    elif runtime_url.startswith("postgres://postgres:"):
        runtime_url = runtime_url.replace("postgres://postgres:", "postgres://guriq_app:", 1)
    elif runtime_url.startswith("postgres://postgres@"):
        runtime_url = runtime_url.replace("postgres://postgres@", "postgres://guriq_app@", 1)

    return create_engine(runtime_url, connect_args=args)


def _make_migration_engine(url: str) -> object:
    """Create the migration engine using guriq_migration role.

    This engine is used by Alembic for schema changes. It has more
    privileges than the runtime role but still NOBYPASSRLS.
    """
    import os
    import sys

    # Check for bootstrap mode - migration engine should warn if bootstrap is active
    use_bootstrap = os.getenv("ALEMBIC_BOOTSTRAP") == "1"
    if use_bootstrap:
        print(
            "[BOOTSTRAP] WARNING: ALEMBIC_BOOTSTRAP=1 detected in migration engine.",
            file=sys.stderr,
            flush=True,
        )
        print(
            "[BOOTSTRAP] This is expected ONLY during initial migration 0006.",
            file=sys.stderr,
            flush=True,
        )
        print(
            "[BOOTSTRAP] After 0006, remove ALEMBIC_BOOTSTRAP=1 from environment.",
            file=sys.stderr,
            flush=True,
        )

    args: dict = {}
    if url.startswith("postgresql"):
        args["sslmode"] = "require"
        args["options"] = "-c statement_timeout=600000"
    # SQLite doesn't support options parameter

    # Replace postgres user with guriq_migration for migrations
    migration_url = url
    if migration_url.startswith("postgresql://postgres:"):
        migration_url = migration_url.replace("postgresql://postgres:", "postgresql://guriq_migration:", 1)
    elif migration_url.startswith("postgresql://postgres@"):
        migration_url = migration_url.replace("postgresql://postgres@", "postgresql://guriq_migration@", 1)
    elif migration_url.startswith("postgres://postgres:"):
        migration_url = migration_url.replace("postgres://postgres:", "postgres://guriq_migration:", 1)
    elif migration_url.startswith("postgres://postgres@"):
        migration_url = migration_url.replace("postgres://postgres@", "postgres://guriq_migration@", 1)

    return create_engine(migration_url, connect_args=args)


# Runtime engine: guriq_app (NOBYPASSRLS)
engine = _make_runtime_engine(DATABASE_URL)

# Migration engine: guriq_migration (used by Alembic)
migration_engine = _make_migration_engine(DATABASE_URL)
