from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import Settings
from .api.v1.router import api_router

# ---------------------------------------------------------------------------
# SQLite JSONB compilation shim
# Maps PostgreSQL JSONB to SQLite JSON for DDL compilation.
# This is needed because models use JSONB from sqlalchemy.dialects.postgresql.
# ---------------------------------------------------------------------------
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.ext.compiler import compiles as _compiles

@_compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"

@_compiles(_JSONB, "pysqlite")
def _compile_jsonb_pysqlite(type_, compiler, **kw):
    return "JSON"

# ---------------------------------------------------------------------------
# Database initialization
# Import all models to register them with Base.metadata, then create tables.
# ---------------------------------------------------------------------------
from .database.base import Base
from .database.connection import engine

# Import all model modules to ensure they're registered with Base.metadata
# The order matters: users must be imported first as other models have FKs to it
from .modules.users import models as users_models
from .modules.roadmap import models as roadmap_models
from .modules.missions import models as missions_models
from .modules.onboarding import models as onboarding_models
from .modules.evaluations import models as evaluations_models
from .modules.ai import models as ai_models

# Create all tables in the database
Base.metadata.create_all(engine)

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router, prefix="/api/v1")

@app.get("/")
def read_root():
    return {"message": "GURIQ API running"}