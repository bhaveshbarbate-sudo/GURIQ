from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from .config import Settings
from .api.v1.router import api_router
from .core.rate_limiter import init_rate_limiter, shutdown_rate_limiter, register_rate_limit_exception_handler
import logging
import os
import sys

# ---------------------------------------------------------------------------
# SQLite JSONB compilation shim
# Maps PostgreSQL JSONB to SQLite JSON for DDL compilation.
# This is needed because models use JSONB from sqlalchemy.dialects.postgresql.
# The shim is registered conditionally based on the detected database dialect
# at engine creation time, so production (PostgreSQL) uses native JSONB
# while test environments (SQLite) get the compatibility mapping.
# ---------------------------------------------------------------------------
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.ext.compiler import compiles as _compiles
from sqlalchemy.engine import Engine as _SAEngine


def _register_sqlite_jsonb_shim() -> None:
    """Register the JSONB -> JSON DDL shim for SQLite only.

    This is safe to call unconditionally: the decorator registrations
    are inert when the target dialect is not SQLite.  We guard on the
    dialect name so that production PostgreSQL engines never pick up
    the shim.
    """

    @_compiles(_JSONB, "sqlite")
    def _compile_jsonb_sqlite(type_, compiler, **kw):
        return "JSON"

    @_compiles(_JSONB, "pysqlite")
    def _compile_jsonb_pysqlite(type_, compiler, **kw):
        return "JSON"


# Register the shim only when the *current* engine dialect is SQLite.
# In production this is PostgreSQL and the shim is skipped entirely.
try:
    from .database.connection import engine as _engine
    if _engine.dialect.name in ("sqlite", "pysqlite"):
        _register_sqlite_jsonb_shim()
except Exception:
    # If the engine cannot be created (e.g. missing DATABASE_URL in
    # some import contexts), fall back to registering the shim so that
    # tests that inject their own SQLite engine still work.
    _register_sqlite_jsonb_shim()

# ---------------------------------------------------------------------------
# SQLite UUID compilation shim
# Maps PostgreSQL UUID (PG_UUID) to SQLite TEXT for DDL compilation.
# This is needed because models use UUID from sqlalchemy.dialects.postgresql.
# The shim is registered conditionally based on the detected database dialect
# at engine creation time, so production (PostgreSQL) uses native UUID
# while test environments (SQLite) get the compatibility mapping.
# ---------------------------------------------------------------------------
from sqlalchemy.dialects.postgresql import UUID as _UUID

def _register_sqlite_uuid_shim() -> None:
    """Register the UUID -> TEXT DDL shim for SQLite only."""
    @_compiles(_UUID, "sqlite")
    def _compile_uuid_sqlite(type_, compiler, **kw):
        return "TEXT"

    @_compiles(_UUID, "pysqlite")
    def _compile_uuid_pysqlite(type_, compiler, **kw):
        return "TEXT"

# Register the shim only when the *current* engine dialect is SQLite.
try:
    from .database.connection import engine as _engine_uuid
    if _engine_uuid.dialect.name in ("sqlite", "pysqlite"):
        _register_sqlite_uuid_shim()
except Exception:
    _register_sqlite_uuid_shim()

# ---------------------------------------------------------------------------
# Database initialization
# Import all models to register them with Base.metadata.
# Schema is managed exclusively by Alembic migrations (alembic/versions/).
# Base.metadata.create_all() is intentionally NOT called here so that
# schema evolution goes through controlled Alembic upgrade/downgrade.
# ---------------------------------------------------------------------------
from .database.base import Base
from .database.connection import engine

# Import all model modules to ensure they're registered with Base.metadata
# The order matters: users and progress models must be imported first as other models have FKs to them.
# user_progress models define UserAchievement, WeeklyReview, and UserProgress which
# are linked to the User model via relationships.
from .models.user_progress import UserProgress, UserAchievement, WeeklyReview
from .modules.users import models as users_models
from .modules.auth import models as auth_models
from .modules.roadmap import models as roadmap_models
from .modules.missions import models as missions_models
from .modules.onboarding import models as onboarding_models
from .modules.evaluations import models as evaluations_models
from .modules.ai import models as ai_models

# NOTE: Schema creation is handled by Alembic. The following line has been
# removed because alembic upgrade head is the source of truth for schema:
# Base.metadata.create_all(engine)

_alembic_logger = logging.getLogger("app.alembic")


def _run_alembic_upgrade() -> None:
    """
    Run alembic upgrade head on application startup.

    This ensures the production database schema is up-to-date before
    the application begins serving requests. If the migration fails,
    the exception is raised and the application will not start,
    which is the desired fail-fast behavior for production.

    Implementation note: We invoke Alembic via its Python API rather
    than shelling out to ``python -m alembic upgrade head``. The
    subprocess approach broke in production because Render runs the
    service with ``rootDir: backend``, which means the working
    directory during startup is ``<repo>/backend``. Alembic then
    looked for ``./alembic.ini`` in that directory and raised
    ``No 'script_location' key found in configuration``.

    Using the Python API sidesteps every cwd / argv / sys.executable
    / sys.path concern: we point Alembic at the absolute path of the
    ``alembic.ini`` file directly, set ``script_location`` to the
    absolute ``alembic/`` directory, and pass ``DATABASE_URL`` to
    the config in-process.
    """
    from alembic.config import Config as _AlembicConfig
    from alembic import command as _alembic_command

    # Resolve the absolute path to alembic.ini regardless of cwd.
    # Path layout: <root>/backend/app/main.py -> <root>/alembic.ini
    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    repo_root = os.path.dirname(backend_dir)
    alembic_ini = os.path.join(repo_root, "alembic.ini")
    alembic_dir = os.path.join(repo_root, "alembic")

    if not os.path.isfile(alembic_ini):
        raise RuntimeError(
            f"alembic.ini not found at expected location: {alembic_ini}. "
            f"Ensure alembic.ini exists at the repository root."
        )
    if not os.path.isdir(alembic_dir):
        raise RuntimeError(
            f"alembic/ directory not found at expected location: {alembic_dir}. "
            f"Ensure the alembic migrations directory exists at the repository root."
        )

    # Build the Alembic Config pointing at the absolute paths.
    cfg = _AlembicConfig(alembic_ini)
    cfg.set_main_option("script_location", alembic_dir)

    # Pass DATABASE_URL through so env.py doesn't have to rely on a
    # .env file (Render injects DATABASE_URL as a real env var).
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        # Escape % characters for configparser interpolation
        cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

    # Note: ALEMBIC_CONNECT_TIMEOUT is consumed directly by alembic/env.py
    # (see run_migrations_online), so we don't pass it through cfg here.
    # Earlier attempts to set sqlalchemy.connect_args via ConfigParser stored
    # a literal Python source string which ConfigParser passed through to
    # engine_from_config as a str, breaking dict parsing in create_engine.

    # Make the backend package importable for env.py (it does
    # ``from app.database.base import Base``).
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    try:
        _alembic_logger.info(
            "Running alembic upgrade head (config=%s, script_location=%s)",
            alembic_ini,
            alembic_dir,
        )
        _alembic_command.upgrade(cfg, "head")
    except Exception as exc:
        raise RuntimeError(
            f"alembic upgrade head failed: {exc}"
        ) from exc


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---------------------------------------------------------------------
    # Lifespan startup diagnostics
    #
    # Production failures here cause uvicorn to exit with status 3 and no
    # traceback in logs when alembic's exception is swallowed by SQLAlchemy's
    # internal logging (uvicorn's error logger writes to stderr but Render's
    # log capture can drop lines from non-default loggers). To make startup
    # failures unambiguously visible we write a sentinel line to *stderr*
    # before and after every step.
    # ---------------------------------------------------------------------
    print("[lifespan] startup begin", file=sys.stderr, flush=True)

    if not Settings().DEBUG:
        print("[lifespan] DEBUG=False -> running alembic upgrade head", file=sys.stderr, flush=True)
        try:
            _run_alembic_upgrade()
            print("[lifespan] alembic upgrade head OK", file=sys.stderr, flush=True)
        except BaseException as _exc:
            import traceback as _tb
            print("[lifespan] alembic upgrade head FAILED", file=sys.stderr, flush=True)
            print(_tb.format_exc(), file=sys.stderr, flush=True)
            raise
    else:
        print("[lifespan] DEBUG=True -> skipping alembic upgrade", file=sys.stderr, flush=True)

    await init_rate_limiter()
    print("[lifespan] rate limiter initialized", file=sys.stderr, flush=True)

    # ---------------------------------------------------------------------
    # Diagnostics (non-secret only): log sanitized database target + version
    # so production deploys can be debugged without exposing credentials.
    # ---------------------------------------------------------------------
    _diag_logger = logging.getLogger("app.startup")
    try:
        from urllib.parse import urlparse as _urlparse
        _s = Settings()
        _db = _urlparse(_s.DATABASE_URL)
        _diag_logger.info(
            "STARTUP-DIAG db_host=%s db_port=%s db_name=%s db_user=%s "
            "ai_provider=%s auth_cookie_secure=%s debug=%s",
            _db.hostname, _db.port, _db.path.lstrip("/"), _db.username,
            _s.AI_PROVIDER, _s.AUTH_COOKIE_SECURE, _s.DEBUG,
        )
        # Mirror to stderr so it appears in Render's log stream even when
        # the logging handler is not yet configured.
        print(
            "[lifespan] STARTUP-DIAG db_host=%s db_port=%s db_name=%s db_user=%s "
            "ai_provider=%s auth_cookie_secure=%s debug=%s" % (
                _db.hostname, _db.port, _db.path.lstrip("/"), _db.username,
                _s.AI_PROVIDER, _s.AUTH_COOKIE_SECURE, _s.DEBUG,
            ),
            file=sys.stderr, flush=True,
        )
    except Exception as _exc:
        _diag_logger.warning("STARTUP-DIAG failed: %s", _exc)
        print("[lifespan] STARTUP-DIAG failed: %s" % _exc, file=sys.stderr, flush=True)

    print("[lifespan] startup complete; yielding", file=sys.stderr, flush=True)
    yield
    print("[lifespan] shutdown begin", file=sys.stderr, flush=True)
    # Shutdown
    await shutdown_rate_limiter()
    print("[lifespan] shutdown complete", file=sys.stderr, flush=True)


app = FastAPI(lifespan=lifespan)
settings = Settings()

# ---------------------------------------------------------------------------
# Security startup validation
# ---------------------------------------------------------------------------
# Fail closed if production is using insecure configuration.
# The critical check: SECRET_KEY must not be the known default placeholder.
# A known secret makes all JWTs forgeable — this is the primary security risk.
_INSECURE_SECRET_KEY_DEFAULTS = {
    "dev-secret-key-change-in-production",
    "change-me-in-production",
}
if settings.SECRET_KEY in _INSECURE_SECRET_KEY_DEFAULTS:
    raise RuntimeError(
        "SECURITY: SECRET_KEY is using a known default/placeholder value. "
        "This makes all JWTs forgeable. "
        "Generate a strong, unique secret with: "
        'python -c "import secrets; print(secrets.token_urlsafe(32))"'
    )

# In production (DEBUG=False), enforce secure configuration.
# These checks fail closed and apply when DEBUG is explicitly False.
# Test environments should set DEBUG=True or override these values explicitly.
if not settings.DEBUG:
    # CORS: when allow_credentials=True, origins cannot contain a wildcard that
    # matches all origins (i.e., "*"). Specific subdomain wildcards like "*.vercel.app"
    # are acceptable as they don't grant access to all origins.
    if "*" in settings.CORS_ORIGINS:
        raise RuntimeError(
            "SECURITY: CORS_ORIGINS cannot contain wildcard '*' when "
            "allow_credentials=True (required for HttpOnly cookies). "
            "Specific origins or subdomain wildcards (e.g., '*.vercel.app') are required."
        )

    # Production requires a real database (not the default SQLite).
    if settings.DATABASE_URL == "sqlite:///./guriq.db":
        raise RuntimeError(
            "SECURITY: Production deployment (DEBUG=False) requires an explicit "
            "DATABASE_URL environment variable pointing to your PostgreSQL database. "
            "The default SQLite URL must not be used in production."
        )

    # Production requires AUTH_COOKIE_SECURE=true for cookie security.
    if not settings.AUTH_COOKIE_SECURE:
        raise RuntimeError(
            "SECURITY: Production deployment (DEBUG=False) requires "
            "AUTH_COOKIE_SECURE=true. Set this environment variable to 'true' "
            "to ensure refresh-token cookies are only sent over HTTPS."
        )

    # Production requires a real AI provider (not mock).
    if settings.AI_PROVIDER == "mock":
        raise RuntimeError(
            "SECURITY: Production deployment (DEBUG=False) requires a real AI "
            "provider. Set AI_PROVIDER (e.g. 'groq', 'openai', 'anthropic') and "
            "the corresponding API key environment variable. 'mock' is for "
            "development/testing only."
        )

register_rate_limit_exception_handler(app)

# Build regex from wildcard patterns in CORS_ORIGINS
# (Starlette's CORSMiddleware treats literal entries only; wildcards require allow_origin_regex)
import re as _re
_cors_origins = settings.CORS_ORIGINS
_exact_origins = [o for o in _cors_origins if '*' not in o]
_wildcards = [o for o in _cors_origins if '*' in o]
_allow_origin_regex = None
if _wildcards:
    # Escape literal dots, convert * to .*
    _regex_parts = [_re.escape(w).replace(r'\*', '.*') for w in _wildcards]
    _allow_origin_regex = r'^(' + '|'.join(_regex_parts) + r')$'

app.add_middleware(
    CORSMiddleware,
    allow_origins=_exact_origins,
    allow_origin_regex=_allow_origin_regex,
    allow_credentials=True,
    # Restrict to methods actually used by the API
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    # Restrict to headers actually used; Authorization for Bearer tokens,
    # Content-Type for JSON bodies. Add others if needed.
    allow_headers=["Authorization", "Content-Type"],
)

# ---------------------------------------------------------------------------
# Security Headers Middleware
# ---------------------------------------------------------------------------
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """
    Add security headers to all responses.

    These headers provide defense-in-depth against common web vulnerabilities:
    - X-Content-Type-Options: nosniff - Prevents MIME type sniffing
    - X-Frame-Options: DENY - Prevents clickjacking (frames)
    - Referrer-Policy: strict-origin-when-cross-origin - Limits referrer info
    - Permissions-Policy: Restricts browser features (camera, mic, geolocation, etc.)
    - Strict-Transport-Security: Enforced via Vercel/HTTPS in production

    Note: CSP is NOT added here because:
    - The API serves JSON only (no HTML/scripts/styles)
    - CSP would require careful tuning for any future HTML endpoints
    - Vercel handles CSP for frontend separately
    """
    response: Response = await call_next(request)

    # Prevent MIME type sniffing
    response.headers["X-Content-Type-Options"] = "nosniff"

    # Prevent clickjacking - API should never be framed
    response.headers["X-Frame-Options"] = "DENY"

    # Limit referrer information
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    # Restrict browser features - API doesn't need any
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(), "
        "payment=(), usb=(), magnetometer=(), accelerometer=(), gyroscope=()"
    )

    # HSTS: add for production HTTPS deployments not behind a proxy that already sets it.
    # In development (HTTP) we skip it to avoid breaking local dev.
    # When behind Vercel or a trusted proxy that terminates TLS, the proxy should set HSTS.
    # If deploying directly (not behind Vercel), we set it here.
    if not settings.DEBUG:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

    return response

# ---------------------------------------------------------------------------
# Global Exception Handler for Unhandled Errors
# ---------------------------------------------------------------------------
# Prevents stack traces and internal details from leaking to clients.
# In production (DEBUG=False), returns a safe generic 500 response.
# In development (DEBUG=True), lets FastAPI's default behavior show details.
from fastapi.responses import JSONResponse
import logging

_exception_logger = logging.getLogger("app.exceptions")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Catch-all handler for unhandled exceptions.

    Returns a safe, generic 500 response. Never leaks:
    - Stack traces
    - File paths
    - Database connection details
    - SQL statements
    - Internal exception objects
    - Environment variables
    - Implementation details
    """
    # Log the full exception for server-side debugging (never exposed to client)
    _exception_logger.exception(
        "Unhandled exception on %s %s",
        request.method,
        request.url.path,
    )

    # Return safe generic response
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Please try again later."},
    )

app.include_router(api_router, prefix="/api/v1")


@app.get("/")
def read_root():
    return {"message": "GURIQ API running"}
