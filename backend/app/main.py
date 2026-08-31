from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from .config import Settings
from .api.v1.router import api_router
from .core.rate_limiter import init_rate_limiter, shutdown_rate_limiter, register_rate_limit_exception_handler
import subprocess
import sys
import os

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

def _run_alembic_upgrade() -> None:
    """
    Run alembic upgrade head on application startup.

    This ensures the production database schema is up-to-date before
    the application begins serving requests. If the migration fails,
    the exception is raised and the application will not start,
    which is the desired fail-fast behavior for production.
    """
    try:
        # alembic.ini lives in the project root, one level above the
        # backend/ directory (which is Render's rootDir). Run alembic
        # from the project root.
        cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        # app/main.py -> backend/app/main.py -> backend -> project root
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"alembic upgrade head failed (exit {result.returncode}): "
                f"{result.stderr.strip() or result.stdout.strip()}"
            )
    except subprocess.TimeoutExpired:
        raise RuntimeError("alembic upgrade head timed out after 120 seconds")
    except FileNotFoundError:
        raise RuntimeError("alembic command not found — ensure it is installed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    if not Settings().DEBUG:
        # Run migrations before starting the app in production
        _run_alembic_upgrade()
    await init_rate_limiter()
    yield
    # Shutdown
    await shutdown_rate_limiter()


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

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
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
