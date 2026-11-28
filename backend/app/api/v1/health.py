from fastapi import APIRouter
import os
import re
import sys
import psycopg2
from sqlalchemy import text
from app.database.connection import engine, migration_engine

router = APIRouter()

@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "GURIQ API"
    }

@router.get("/db-diagnostics")
async def db_diagnostics():
    """Internal diagnostic endpoint for production database troubleshooting.
    Tests both direct psycopg2 and SQLAlchemy engine connections.
    """
    import os
    import sys
    import re
    import psycopg2
    from sqlalchemy import text
    from app.database.connection import engine

    pid = os.getpid()
    instance = os.getenv("RENDER_INSTANCE_ID", "unknown")
    deploy = os.getenv("RENDER_DEPLOY_ID", "unknown")

    engine_url = str(engine.url)
    sanitized_url = re.sub(r':([^:@/]+)@', ':***@', str(engine.url))
    pw_present = engine.url.password is not None
    pw_len = len(engine.url.password) if engine.url.password else 0

    # Sanitized engine diagnostics
    print(
        f"[DB-DIAG] pid={os.getpid()} "
        f"instance={os.getenv('RENDER_INSTANCE_ID', 'unknown')} "
        f"deploy={os.getenv('RENDER_DEPLOY_ID', 'unknown')} "
        f"engine_id={id(engine)} "
        f"pool_id={id(engine.pool)} "
        f"username={engine.url.username} "
        f"host={engine.url.host} "
        f"port={engine.url.port} "
        f"database={engine.url.database} "
        f"pw_present={pw_present} "
        f"pw_len={pw_len} "
        f"url={re.sub(r':([^:@/]+)@', ':***@', str(engine.url))}",
        file=sys.stderr, flush=True,
    )

    # Test A: Direct psycopg2 connection with effective credentials
    direct_result = "FAILED"
    try:
        conn = psycopg2.connect(
            host=engine.url.host,
            port=engine.url.port,
            dbname=engine.url.database,
            user=engine.url.username,
            password=engine.url.password,
            sslmode="require",
            connect_timeout=10,
        )
        with conn.cursor() as cur:
            cur.execute("SELECT current_user, current_database()")
            row = cur.fetchone()
            direct_result = f"SUCCESS user={row[0]} db={row[1]}"
        conn.close()
    except Exception as e:
        direct_result = f"FAILED: {type(e).__name__}"

    # Test B: SQLAlchemy engine with actual production engine
    sqlalchemy_result = "FAILED"
    try:
        with engine.connect() as conn:
            from sqlalchemy import text
            result = conn.execute(text("SELECT current_user, current_database()"))
            row = result.fetchone()
            sqlalchemy_result = f"SUCCESS user={row[0]} db={row[1]}"
    except Exception as e:
        sqlalchemy_result = f"FAILED: {type(e).__name__}"

    # Log diagnostic results
    print(
        f"[DB-DIAG] pid={os.getpid()} "
        f"instance={os.getenv('RENDER_INSTANCE_ID', 'unknown')} "
        f"deploy={os.getenv('RENDER_DEPLOY_ID', 'unknown')} "
        f"direct_psycopg2={direct_result} "
        f"sqlalchemy={sqlalchemy_result} "
        f"engine_id={id(engine)} "
        f"pool_id={id(engine.pool)} "
        f"username={engine.url.username} "
        f"host={engine.url.host} "
        f"port={engine.url.port} "
        f"database={engine.url.database} "
        f"pw_present={pw_present} "
        f"pw_len={len(engine.url.password) if engine.url.password else 0}",
        file=sys.stderr, flush=True,
    )

    return {
        "direct_psycopg2": direct_result,
        "sqlalchemy": sqlalchemy_result,
        "engine_username": engine.url.username,
        "engine_host": engine.url.host,
        "engine_port": engine.url.port,
        "engine_database": engine.url.database,
        "password_present": pw_present,
        "password_length": pw_len,
        "pid": os.getpid(),
        "instance": os.getenv("RENDER_INSTANCE_ID", "unknown"),
        "deploy": os.getenv("RENDER_DEPLOY_ID", "unknown"),
    }

@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "GURIQ API"
    }

@router.get("/migration-version")
def migration_version():
    """Return the current alembic revision for production debugging."""
    import os
    import sys
    import re
    import traceback
    from alembic.runtime.migration import MigrationContext
    import psycopg2

    try:
        # Use migration_engine (guriq_migration role) for alembic revision queries
        # Sanitized diagnostics for production debugging
        sanitized_url = re.sub(r':([^:@/]+)@', ':***@', str(migration_engine.url))

        print(
            f"[MIG-VERSION-DIAG] pid={os.getpid()} "
            f"instance={os.getenv('RENDER_INSTANCE_ID', 'unknown')} "
            f"deploy={os.getenv('RENDER_DEPLOY_ID', 'unknown')} "
            f"engine_id={id(migration_engine)} "
            f"pool_id={id(migration_engine.pool)} "
            f"username={migration_engine.url.username} "
            f"host={migration_engine.url.host} "
            f"port={migration_engine.url.port} "
            f"database={migration_engine.url.database} "
            f"pw_present={migration_engine.url.password is not None} "
            f"pw_len={len(migration_engine.url.password) if migration_engine.url.password else 0} "
            f"url={re.sub(r':([^:@/]+)@', ':***@', str(migration_engine.url))}",
            file=sys.stderr, flush=True,
        )

        # Test A: Direct psycopg2 connection with effective credentials
        direct_result = "FAILED"
        try:
            conn = psycopg2.connect(
                host=migration_engine.url.host,
                port=migration_engine.url.port,
                dbname=migration_engine.url.database,
                user=migration_engine.url.username,
                password=migration_engine.url.password,
                sslmode="require",
                connect_timeout=10,
            )
            with conn.cursor() as cur:
                cur.execute("SELECT current_user, current_database()")
                row = cur.fetchone()
                direct_result = f"SUCCESS user={row[0]} db={row[1]}"
            conn.close()
        except Exception as e:
            direct_result = f"FAILED: {type(e).__name__}"

        # Test B: SQLAlchemy engine with actual production engine
        sqlalchemy_result = "FAILED"
        alembic_rev = None
        try:
            with migration_engine.connect() as conn:
                context = MigrationContext.configure(conn)
                current_rev = context.get_current_revision()
                sqlalchemy_result = f"SUCCESS rev={current_rev}"
                alembic_rev = current_rev
            return {"alembic_revision": alembic_rev}
        except Exception as e:
            sqlalchemy_result = f"FAILED: {type(e).__name__}"
            return {"error": str(e), "alembic_revision": None}
        finally:
            # Log diagnostic results
            sanitized_url = re.sub(r':([^:@/]+)@', ':***@', str(migration_engine.url))
            print(
                f"[MIG-VERSION-DIAG] pid={os.getpid()} "
                f"instance={os.getenv('RENDER_INSTANCE_ID', 'unknown')} "
                f"deploy={os.getenv('RENDER_DEPLOY_ID', 'unknown')} "
                f"direct_psycopg2={direct_result} "
                f"sqlalchemy={sqlalchemy_result} "
                f"engine_id={id(migration_engine)} "
                f"pool_id={id(migration_engine.pool)} "
                f"username={migration_engine.url.username} "
                f"host={migration_engine.url.host} "
                f"port={migration_engine.url.port} "
                f"db={migration_engine.url.database} "
                f"pw_present={migration_engine.url.password is not None} "
                f"pw_len={len(migration_engine.url.password) if migration_engine.url.password else 0}",
                file=sys.stderr, flush=True,
            )
    except Exception as e:
        import traceback
        print(f"[MIG-VERSION-DIAG] FAILED: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return {"error": str(e), "alembic_revision": None}