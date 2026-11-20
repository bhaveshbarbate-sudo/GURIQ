from sqlalchemy import create_engine
from app.config import Settings
import os
import re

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

    # Safe diagnostics: report variable presence and basic properties
    # without logging credentials
    app_pw_set = app_password is not None
    app_pw_len = len(app_password) if app_pw_set else 0
    app_pw_stripped = app_password.strip() if app_pw_set else ""
    app_pw_has_quotes = app_pw_stripped.startswith('"') and app_pw_stripped.endswith('"') if app_pw_set else False
    if app_pw_has_quotes:
        app_pw_stripped = app_pw_stripped[1:-1]
    print(
        f"[DB-DIAG] runtime: GURIQ_APP_PASSWORD present={app_pw_set} len={app_pw_len} "
        f"stripped_len={len(app_pw_stripped)} has_quotes={app_pw_has_quotes} role=guriq_app",
        file=sys.stderr, flush=True,
    )

    # Handle Supabase pooler format: postgres.<project-ref>:password@host/db
    # and standard postgres:password@host/db or postgres@host/db
    # Pattern matches: postgres (with optional .project-ref), then optional :password, then @
    # Preserve project_ref (.tuayiqyqxvsiysivexmk) for Supabase pooler tenant identification
    def _rewrite_user(match):
        scheme = match.group(1)
        project_ref = match.group(2) or ""  # .tuayiqyqxvsiysivexmk
        password_part = match.group(3)  # :password or None
        if password_part:
            # password_part includes leading ':', so strip it
            password = password_part[1:]
        else:
            password = app_pw_stripped if app_pw_stripped else app_password
        return f"{scheme}://guriq_app{project_ref}:{password}@"

    runtime_url = re.sub(
        r'^(postgresql|postgres)://postgres(\.\w+)?(:[^@]+)?@',
        _rewrite_user,
        runtime_url
    )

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

    # Safe diagnostics: report variable presence and basic properties
    mig_pw_set = migration_password is not None
    mig_pw_len = len(migration_password) if mig_pw_set else 0
    mig_pw_stripped = migration_password.strip() if mig_pw_set else ""
    mig_pw_has_quotes = mig_pw_stripped.startswith('"') and mig_pw_stripped.endswith('"') if mig_pw_set else False
    if mig_pw_has_quotes:
        mig_pw_stripped = mig_pw_stripped[1:-1]
    print(
        f"[DB-DIAG] migration: GURIQ_MIGRATION_PASSWORD present={mig_pw_set} len={mig_pw_len} "
        f"stripped_len={len(mig_pw_stripped)} has_quotes={mig_pw_has_quotes} role=guriq_migration",
        file=sys.stderr, flush=True,
    )

    # Handle Supabase pooler format: postgres.<project-ref>:password@host/db
    # and standard postgres:password@host/db or postgres@host/db
    # Pattern matches: postgres (with optional .project-ref), then optional :password, then @
    # Preserve project_ref (.tuayiqyqxvsiysivexmk) for Supabase pooler tenant identification
    def _rewrite_user(match):
        scheme = match.group(1)
        project_ref = match.group(2) or ""  # .tuayiqyqxvsiysivexmk
        password_part = match.group(3)  # :password or None
        if password_part:
            # password_part includes leading ':', so strip it
            password = password_part[1:]
        else:
            password = mig_pw_stripped if mig_pw_stripped else migration_password
        return f"{scheme}://guriq_migration{project_ref}:{password}@"

    migration_url = re.sub(
        r'^(postgresql|postgres)://postgres(\.\w+)?(:[^@]+)?@',
        _rewrite_user,
        migration_url
    )

    return create_engine(migration_url, connect_args=args)


# Runtime engine: guriq_app (NOBYPASSRLS)
engine = _make_runtime_engine(DATABASE_URL)

# Migration engine: guriq_migration (used by Alembic)
migration_engine = _make_migration_engine(DATABASE_URL)
