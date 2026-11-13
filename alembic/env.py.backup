from logging.config import fileConfig
import os
import sys

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Add the backend directory to sys.path so we can import the app
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'backend'))

# Load environment variables from backend/.env
from dotenv import load_dotenv
backend_dir = os.path.join(os.path.dirname(__file__), '..', 'backend')
load_dotenv(os.path.join(backend_dir, '.env'))

# Get DATABASE_URL from environment
database_url = os.getenv('DATABASE_URL')
if database_url:
    # Escape % characters for configparser interpolation
    database_url = database_url.replace('%', '%%')
    # Resolve relative paths against the backend directory, not the current working directory
    if database_url.startswith('sqlite:///./'):
        # sqlite:///./guriq.db -> absolute path to backend/guriq.db
        db_filename = database_url[len('sqlite:///./'):]
        database_url = f'sqlite:///{os.path.join(backend_dir, db_filename)}'
    else:
        # For PostgreSQL, use guriq_migration role for migrations
        # (separate identity from runtime guriq_app role)
        # Check if we should use bootstrap identity for role creation
        use_bootstrap = os.getenv("ALEMBIC_BOOTSTRAP") == "1"
        if use_bootstrap:
            # =========================================================================
            # BOOTSTRAP MODE WARNING (alembic/env.py)
            # =========================================================================
            # ALEMBIC_BOOTSTRAP=1 is set. This means migrations will run as the
            # postgres superuser (from DATABASE_URL) instead of the guriq_migration role.
            # This is REQUIRED for the initial migration 0006 that creates the
            # guriq_migration role, but MUST BE DISABLED after that migration succeeds.
            # Leaving it enabled would allow migrations to bypass NOBYPASSRLS.
            # =========================================================================
            print(
                "[BOOTSTRAP] *************************************************************",
                file=sys.stderr,
                flush=True,
            )
            print(
                "[BOOTSTRAP] ALEMBIC_BOOTSTRAP=1 DETECTED — PRIVILEGED MIGRATION MODE ACTIVE",
                file=sys.stderr,
                flush=True,
            )
            print(
                "[BOOTSTRAP] Migrations will run as postgres superuser (DATABASE_URL identity).",
                file=sys.stderr,
                flush=True,
            )
            print(
                "[BOOTSTRAP] This is required ONLY for initial migration 0006 (role creation).",
                file=sys.stderr,
                flush=True,
            )
            print(
                "[BOOTSTRAP] AFTER 0006 SUCCEEDS, REMOVE ALEMBIC_BOOTSTRAP=1 FROM ENVIRONMENT.",
                file=sys.stderr,
                flush=True,
            )
            print(
                "[BOOTSTRAP] Leaving it enabled allows superuser DDL and bypasses NOBYPASSRLS.",
                file=sys.stderr,
                flush=True,
            )
            print(
                "[BOOTSTRAP] *************************************************************",
                file=sys.stderr,
                flush=True,
            )
            # Use the postgres superuser URL (no rewrite)
        else:
            # Rewrite URL to use guriq_migration role with GURIQ_MIGRATION_PASSWORD
            from urllib.parse import urlparse, parse_qs, urlunparse

            # Parse URL to extract query parameters
            parsed = urlparse(database_url)
            query_params = parse_qs(parsed.query)

            # Build connect_args from URL query params (e.g., sslmode)
            # This will be passed via config to engine_from_config
            connect_args = {}
            if "sslmode" in query_params:
                connect_args["sslmode"] = query_params["sslmode"][0]
            elif database_url.startswith('postgresql'):
                connect_args["sslmode"] = "require"
            if "options" in query_params:
                connect_args["options"] = query_params["options"][0]
            else:
                connect_args["options"] = "-c statement_timeout=600000"

            # Remove query params from URL for user/password substitution
            url_without_query = urlunparse((
                parsed.scheme,
                parsed.netloc,
                parsed.path,
                parsed.params,
                '',
                parsed.fragment
            ))

            # Rewrite URL to use guriq_migration role with GURIQ_MIGRATION_PASSWORD
            migration_password = os.getenv("GURIQ_MIGRATION_PASSWORD")
            migration_url = url_without_query
            if migration_url.startswith('postgresql://postgres:'):
                # postgresql://postgres:password@host/db -> postgresql://guriq_migration:MIGRATION_PASSWORD@host/db
                rest = migration_url.split("@", 1)[1]
                migration_url = f'postgresql://guriq_migration:{migration_password}@{rest}'
            elif migration_url.startswith('postgresql://postgres@'):
                # postgresql://postgres@host/db -> postgresql://guriq_migration:MIGRATION_PASSWORD@host/db
                rest = migration_url.split("@", 1)[1]
                migration_url = f'postgresql://guriq_migration:{migration_password}@{rest}'
            elif migration_url.startswith('postgres://postgres:'):
                rest = migration_url.split("@", 1)[1]
                migration_url = f'postgres://guriq_migration:{migration_password}@{rest}'
            elif migration_url.startswith('postgres://postgres@'):
                rest = migration_url.split("@", 1)[1]
                migration_url = f'postgres://guriq_migration:{migration_password}@{rest}'
            database_url = migration_url

            # Store connect_args in the section dict for engine_from_config to pick up
            # We'll set this in run_migrations_online
            # Don't store as JSON string in config - configparser breaks it
    config.set_main_option('sqlalchemy.url', database_url)

# add your model's MetaData object here
# for 'autogenerate' support
from app.database.base import Base
# Import all model modules to ensure they're registered with Base.metadata
# The order matters: users must be imported first as other models have FKs to it
from app.modules.users import models as users_models
from app.modules.roadmap import models as roadmap_models
from app.modules.missions import models as missions_models
from app.modules.onboarding import models as onboarding_models
from app.modules.evaluations import models as evaluations_models
from app.modules.ai import models as ai_models
from app.modules.memory import models as memory_models
from app.modules.content import models as content_models

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migration in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to
    the script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migration in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    section = config.get_section(config.config_ini_section, {})

    # Pass a bounded psycopg2 connect_timeout when configured. Without this,
    # a bad DSN (wrong host/port/credentials) can hang the FastAPI lifespan
    # indefinitely while psycopg2 waits for the TCP connect / auth response.
    connect_timeout_env = os.getenv("ALEMBIC_CONNECT_TIMEOUT")
    if connect_timeout_env:
        try:
            connect_timeout = int(connect_timeout_env)
        except ValueError:
            connect_timeout = 10
        section["connect_args"] = {"connect_timeout": connect_timeout}

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()