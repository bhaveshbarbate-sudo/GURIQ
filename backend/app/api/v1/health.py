from fastapi import APIRouter

router = APIRouter()

@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "GURIQ API"
    }

@router.get("/migration-version")
def migration_version():
    """Return the current alembic revision for production debugging."""
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        from alembic.runtime.migration import MigrationContext
        from app.database.connection import engine

        with engine.connect() as conn:
            context = MigrationContext.configure(conn)
            current_rev = context.get_current_revision()
        return {"alembic_revision": current_rev}
    except Exception as e:
        return {"error": str(e), "alembic_revision": None}