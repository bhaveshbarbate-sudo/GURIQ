from logging.config import fileConfig
import os
import sys

from sqlalchemy import create_engine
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
            # Normal mode: Rewrite URL to use guriq_migration role with GURIQ_MIGRATION_PASSWORD
            migration_password = os.getenv("GURIQ_MIGRATION_PASSWORD")
            if not migration_password:
                raise RuntimeError(
                    "GURIQ_MIGRATION_PASSWORD is required for normal migration mode. "
                    "Set GURIQ_MIGRATION_PASSWORD or use ALEMBIC_BOOTSTRAP=1 for initial bootstrap."
                )
            # Normalize password: strip surrounding whitespace and matching outer quotes
            # (Render may inject passwords with surrounding quotes/whitespace)
            original_len = len(migration_password)
            migration_password = migration_password.strip()
            stripped_len = len(migration_password)
            quote_removed = False
            if len(migration_password) >= 2:
                if (migration_password[0] == '"' and migration_password[-1] == '"') or \
                   (migration_password[0] == "'" and migration_password[-1] == "'"):
                    migration_password = migration_password[1:-1]
                    quote_removed = True
            # Safe diagnostic logging - never log the password itself
            has_boundary_whitespace = original_len != stripped_len
            print(
                f"[DB-DIAG] alembic: GURIQ_MIGRATION_PASSWORD present=True "
                f"original_len={original_len} stripped_len={len(migration_password)} "
                f"boundary_whitespace={has_boundary_whitespace} quotes_removed={quote_removed}",
                file=sys.stderr, flush=True,
            )

            # Handle Supabase pooler format: postgres.project_ref (with dot)
            # Use SQLAlchemy's URL parsing for robust handling
            from sqlalchemy.engine import make_url
            sa_url = make_url(database_url)

            # Check if username starts with "postgres" (either "postgres" or "postgres.project_ref")
            if sa_url.username and sa_url.username.startswith("postgres"):
                # Extract project_ref if present (format: postgres.project_ref)
                if sa_url.username == "postgres":
                    new_username = "guriq_migration"
                else:
                    # postgres.project_ref -> guriq_migration.project_ref
                    project_ref = sa_url.username[len("postgres."):]
                    new_username = f"guriq_migration.{project_ref}"

                # Reconstruct URL with new username and migration password
                # Store the URL object with actual password for engine creation
            # We'll create the engine directly in run_migrations_online to avoid password masking
            new_sa_url = sa_url.set(
                username=new_username,
                password=migration_password,
            )
            # Store the URL object in the config for run_migrations_online to use
            # We can't store URL object in config, so we'll reconstruct in run_migrations_online
            # Store the password separately and reconstruct URL in run_migrations_online
            config.set_main_option('sqlalchemy.url', url_without_query)
            config.set_main_option('guriq_migration_username', new_username)
            config.set_main_option('guriq_migration_password', migration_password)
        else:
            # Bootstrap mode: preserve the postgres superuser URL (query params removed)
            database_url = url_without_query
            config.set_main_option('sqlalchemy.url', database_url)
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
    # Reconstruct the URL with the correct migration credentials
    # This avoids the password masking issue with str(URL) -> engine_from_config
    base_url = config.get_main_option('sqlalchemy.url')

    # Check if we have stored migration credentials
    migration_username = config.get_main_option('guriq_migration_username')
    migration_password = config.get_main_option('guriq_migration_password')

    if migration_username and migration_password:
        # Reconstruct URL with migration credentials
        from sqlalchemy.engine import make_url
        base_sa_url = make_url(base_url)
        migration_sa_url = base_sa_url.set(
            username=migration_username,
            password=migration_password,
        )
        sqlalchemy_url = migration_sa_url
    else:
        sqlalchemy_url = base_url

    # Pass a bounded psycopg2 connect_timeout when configured. Without this,
    # a bad DSN (wrong host/port/credentials) can hang the FastAPI lifespan
    # indefinitely while psycopg2 waits for the TCP connect / auth response.
    connect_timeout_env = os.getenv("ALEMBIC_CONNECT_TIMEOUT")
    if connect_timeout_env:
        try:
            connect_timeout = int(connect_timeout_env)
        except ValueError:
            connect_timeout = 10
    else:
        connect_timeout = 10

    connect_args = {"connect_timeout": connect_timeout}

    # Create engine directly with the URL object (not str) to preserve password
    connectable = create_engine(
        sqlalchemy_url,
        connect_args={"connect_timeout": connect_timeout},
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