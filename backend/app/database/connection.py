from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from app.config import Settings
import os
import re

settings = Settings()
DATABASE_URL = settings.DATABASE_URL


def _make_runtime_engine(url: str) -> object:
    """Create the runtime engine using guriq_app role.

    This engine authenticates as guriq_app (NOBYPASSRLS) for all
    application requests. The role is created by migration 0006.
    Supabase shared pooler requires username format: role.project_ref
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

    # Parse URL using SQLAlchemy's make_url for robust parsing
    sa_url = make_url(url)

    # For SQLite, use as-is (no username/password rewriting needed)
    if sa_url.drivername == "sqlite":
        # SQLite doesn't support username/password - return as-is for tests
        args: dict = {}
        query_params = dict(sa_url.query)
        if "options" in query_params:
            args["options"] = query_params["options"]
        else:
            args["options"] = "-c statement_timeout=300000"
        return create_engine(url, connect_args=args)

    # Extract project_ref from original username (postgres.project_ref)
    # Expected format: postgres.project_ref (Supabase pooler)
    # For local/dev environments, fallback to original username if not postgres.
    original_username = sa_url.username or ""
    if original_username.startswith("postgres."):
        project_ref = original_username[len("postgres."):]  # Extract 'tuayiqyqxvsiysivexmk'
    elif original_username == "postgres":
        # Local dev with plain postgres user - no project_ref needed
        project_ref = ""
    else:
        # Unknown format - fail closed in production
        raise RuntimeError(
            f"DATABASE_URL username '{original_username}' does not match expected format 'postgres.<project_ref>' or 'postgres'. "
            "Supabase pooler requires 'postgres.<project_ref>' format. "
            "Cannot determine project reference for guriq_app role."
        )

    # Get password from env (strip quotes if present)
    app_password = os.getenv("GURIQ_APP_PASSWORD")
    if app_password is None:
        raise RuntimeError("GURIQ_APP_PASSWORD environment variable is not set")

    # Strip surrounding quotes if present (Render may include them)
    app_pw_stripped = app_password.strip()
    if app_pw_stripped.startswith('"') and app_pw_stripped.endswith('"'):
        app_pw_stripped = app_pw_stripped[1:-1]
    elif app_pw_stripped.startswith("'") and app_pw_stripped.endswith("'"):
        app_pw_stripped = app_pw_stripped[1:-1]

    # Build new username with project_ref preserved: guriq_app.project_ref (if project_ref exists)
    if project_ref:
        new_username = f"guriq_app.{project_ref}"
    else:
        new_username = "guriq_app"

    # Safe diagnostics: report variable presence and basic properties
    # without logging credentials
    app_pw_set = app_password is not None
    app_pw_len = len(app_password) if app_pw_set else 0
    app_pw_has_quotes = (app_password.strip().startswith('"') and app_password.strip().endswith('"')) if app_pw_set else False
    print(
        f"[DB-DIAG] runtime: GURIQ_APP_PASSWORD present={app_pw_set} len={app_pw_len} "
        f"stripped_len={len(app_pw_stripped)} has_quotes={app_pw_has_quotes} role={new_username}",
        file=sys.stderr, flush=True,
    )

    # Build connect_args from URL query params (e.g., sslmode)
    args: dict = {}
    query_params = dict(sa_url.query)
    if "sslmode" in query_params:
        args["sslmode"] = query_params["sslmode"]
    elif sa_url.drivername.startswith("postgresql"):
        args["sslmode"] = "require"
    if "options" in query_params:
        args["options"] = query_params["options"]
    else:
        args["options"] = "-c statement_timeout=300000"
    # SQLite doesn't support options parameter

    # Use SQLAlchemy URL.set() to construct the new URL with proper encoding
    new_sa_url = sa_url.set(
        username=new_username,
        password=app_pw_stripped if app_pw_stripped else app_password,
    )

    # Preserve existing query parameters and SSL settings
    # The set() method preserves query parameters automatically
    # Pass URL object directly to create_engine to avoid password masking
    # str(URL) masks password as ***, which would be sent as literal password

    # PHASE 4: Safe production diagnostics - log connection parameters without credentials
    print(
        f"[DB-DIAG] runtime: engine_created credential_present={app_password is not None} "
        f"credential_length={len(app_password) if app_password else 0} "
        f"has_whitespace={app_password != app_password.strip() if app_password else False} "
        f"effective_username={new_username} hostname={new_sa_url.host} "
        f"port={new_sa_url.port} database={new_sa_url.database} "
        f"dialect={new_sa_url.drivername}",
        file=sys.stderr, flush=True,
    )

    return create_engine(new_sa_url, connect_args=args)


def _make_migration_engine(url: str) -> object:
    """Create the migration engine using guriq_migration role.

    This engine is used by Alembic for schema changes. It has more
    privileges than the runtime role but still NOBYPASSRLS.
    Supabase shared pooler requires username format: role.project_ref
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

    # Parse URL using SQLAlchemy's make_url for robust parsing
    sa_url = make_url(url)

    # For SQLite, use as-is (no username/password rewriting needed)
    if sa_url.drivername == "sqlite":
        # SQLite doesn't support username/password - return as-is for tests
        args: dict = {}
        query_params = dict(sa_url.query)
        if "options" in query_params:
            args["options"] = query_params["options"]
        else:
            args["options"] = "-c statement_timeout=600000"
        return create_engine(url, connect_args=args)

    # Extract project_ref from original username (postgres.project_ref)
    # Expected format: postgres.project_ref (Supabase pooler)
    # For local/dev environments, fallback to original username if not postgres.
    original_username = sa_url.username or ""
    if original_username.startswith("postgres."):
        project_ref = original_username[len("postgres."):]  # Extract 'tuayiqyqxvsiysivexmk'
    elif original_username == "postgres":
        # Local dev with plain postgres user - no project_ref needed
        project_ref = ""
    else:
        # Unknown format - fail closed in production
        raise RuntimeError(
            f"DATABASE_URL username '{original_username}' does not match expected format 'postgres.<project_ref>' or 'postgres'. "
            "Supabase pooler requires 'postgres.<project_ref>' format. "
            "Cannot determine project reference for guriq_app role."
        )

    # Get password from env (strip quotes if present)
    migration_password = os.getenv("GURIQ_MIGRATION_PASSWORD")
    if migration_password is None:
        raise RuntimeError("GURIQ_MIGRATION_PASSWORD environment variable is not set")

    # Strip surrounding quotes if present (Render may include them)
    mig_pw_stripped = migration_password.strip()
    if mig_pw_stripped.startswith('"') and mig_pw_stripped.endswith('"'):
        mig_pw_stripped = mig_pw_stripped[1:-1]
    elif mig_pw_stripped.startswith("'") and mig_pw_stripped.endswith("'"):
        mig_pw_stripped = mig_pw_stripped[1:-1]

    # Build new username with project_ref preserved: guriq_migration.project_ref (if project_ref exists)
    if project_ref:
        new_username = f"guriq_migration.{project_ref}"
    else:
        new_username = "guriq_migration"

    # Safe diagnostics: report variable presence and basic properties
    # without logging credentials
    mig_pw_set = migration_password is not None
    mig_pw_len = len(migration_password) if mig_pw_set else 0
    mig_pw_has_quotes = (migration_password.strip().startswith('"') and migration_password.strip().endswith('"')) if mig_pw_set else False
    print(
        f"[DB-DIAG] migration: GURIQ_MIGRATION_PASSWORD present={mig_pw_set} len={mig_pw_len} "
        f"stripped_len={len(mig_pw_stripped)} has_quotes={mig_pw_has_quotes} role={new_username}",
        file=sys.stderr, flush=True,
    )

    # Build connect_args from URL query params (e.g., sslmode)
    args: dict = {}
    query_params = dict(sa_url.query)
    if "sslmode" in query_params:
        args["sslmode"] = query_params["sslmode"]
    elif sa_url.drivername.startswith("postgresql"):
        args["sslmode"] = "require"
    if "options" in query_params:
        args["options"] = query_params["options"]
    else:
        args["options"] = "-c statement_timeout=600000"
    # SQLite doesn't support options parameter

    # Use SQLAlchemy URL.set() to construct the new URL with proper encoding
    new_sa_url = sa_url.set(
        username=new_username,
        password=mig_pw_stripped if mig_pw_stripped else migration_password,
    )

    # Preserve existing query parameters and SSL settings
    # Pass URL object directly to create_engine to avoid password masking
    # str(URL) masks password as ***, which would be sent as literal password

    # PHASE 4: Safe production diagnostics - log connection parameters without credentials
    print(
        f"[DB-DIAG] migration: engine_created credential_present={migration_password is not None} "
        f"credential_length={len(migration_password) if migration_password else 0} "
        f"has_whitespace={migration_password != migration_password.strip() if migration_password else False} "
        f"effective_username={new_username} hostname={new_sa_url.host} "
        f"port={new_sa_url.port} database={new_sa_url.database} "
        f"dialect={new_sa_url.drivername}",
        file=sys.stderr, flush=True,
    )

    return create_engine(new_sa_url, connect_args=args)


# Runtime engine: guriq_app (NOBYPASSRLS)
engine = _make_runtime_engine(DATABASE_URL)

# Migration engine: guriq_migration (used by Alembic)
migration_engine = _make_migration_engine(DATABASE_URL)

# Force connection pool validation and recycling to prevent stale connections
# These settings help with Supabase session pooler connections
for eng in [engine, migration_engine]:
    eng.pool._recycle = 60  # 1 minute - aggressive recycling for Supabase pooler
    eng.pool._pre_ping = True
