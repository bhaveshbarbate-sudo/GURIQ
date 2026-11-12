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
    from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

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

    # Parse URL to extract query parameters
    parsed = urlparse(url)
    query_params = parse_qs(parsed.query)

    # Build connect_args from URL query params (e.g., sslmode)
    args: dict = {}
    if "sslmode" in query_params:
        args["sslmode"] = query_params["sslmode"][0]
    elif url.startswith("postgresql"):
        args["sslmode"] = "require"
    if "options" in query_params:
        args["options"] = query_params["options"][0]
    else:
        args["options"] = "-c statement_timeout=300000"
    # SQLite doesn't support options parameter

    # Remove query params from URL for user/password substitution
    # Rebuild URL without query params
    url_without_query = urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        parsed.params,
        '',
        parsed.fragment
    ))

    # Replace postgres user with guriq_app for runtime, using GURIQ_APP_PASSWORD
    runtime_url = url_without_query
    app_password = os.getenv("GURIQ_APP_PASSWORD")
    if runtime_url.startswith("postgresql://postgres:"):
        # postgresql://postgres:password@host/db -> postgresql://guriq_app:APP_PASSWORD@host/db
        rest = runtime_url.split("@", 1)[1]
        runtime_url = f"postgresql://guriq_app:{app_password}@{rest}"
    elif runtime_url.startswith("postgresql://postgres@"):
        # postgresql://postgres@host/db -> postgresql://guriq_app:APP_PASSWORD@host/db
        rest = runtime_url.split("@", 1)[1]
        runtime_url = f"postgresql://guriq_app:{app_password}@{rest}"
    elif runtime_url.startswith("postgres://postgres:"):
        rest = runtime_url.split("@", 1)[1]
        runtime_url = f"postgres://guriq_app:{app_password}@{rest}"
    elif runtime_url.startswith("postgres://postgres@"):
        rest = runtime_url.split("@", 1)[1]
        runtime_url = f"postgres://guriq_app:{app_password}@{rest}"

    return create_engine(runtime_url, connect_args=args)


def _make_migration_engine(url: str) -> object:
    """Create the migration engine using guriq_migration role.

    This engine is used by Alembic for schema changes. It has more
    privileges than the runtime role but still NOBYPASSRLS.
    """
    import os
    import sys
    from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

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

    # Parse URL to extract query parameters
    parsed = urlparse(url)
    query_params = parse_qs(parsed.query)

    # Build connect_args from URL query params (e.g., sslmode)
    args: dict = {}
    if "sslmode" in query_params:
        args["sslmode"] = query_params["sslmode"][0]
    elif url.startswith("postgresql"):
        args["sslmode"] = "require"
    if "options" in query_params:
        args["options"] = query_params["options"][0]
    else:
        args["options"] = "-c statement_timeout=600000"
    # SQLite doesn't support options parameter

    # Remove query params from URL for user/password substitution
    url_without_query = urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        parsed.params,
        '',
        parsed.fragment
    ))

    # Replace postgres user with guriq_migration for migrations, using GURIQ_MIGRATION_PASSWORD
    migration_url = url_without_query
    migration_password = os.getenv("GURIQ_MIGRATION_PASSWORD")
    if migration_url.startswith("postgresql://postgres:"):
        # postgresql://postgres:password@host/db -> postgresql://guriq_migration:MIGRATION_PASSWORD@host/db
        rest = migration_url.split("@", 1)[1]
        migration_url = f"postgresql://guriq_migration:{migration_password}@{rest}"
    elif migration_url.startswith("postgresql://postgres@"):
        # postgresql://postgres@host/db -> postgresql://guriq_migration:MIGRATION_PASSWORD@host/db
        rest = migration_url.split("@", 1)[1]
        migration_url = f"postgresql://guriq_migration:{migration_password}@{rest}"
    elif migration_url.startswith("postgres://postgres:"):
        rest = migration_url.split("@", 1)[1]
        migration_url = f"postgres://guriq_migration:{migration_password}@{rest}"
    elif migration_url.startswith("postgres://postgres@"):
        rest = migration_url.split("@", 1)[1]
        migration_url = f"postgres://guriq_migration:{migration_password}@{rest}"

    return create_engine(migration_url, connect_args=args)


# Runtime engine: guriq_app (NOBYPASSRLS)
engine = _make_runtime_engine(DATABASE_URL)

# Migration engine: guriq_migration (used by Alembic)
migration_engine = _make_migration_engine(DATABASE_URL)
