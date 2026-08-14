"""
Apply two fixes to _verify_phase25.py:
  Fix 1: Monkeypatch app.core.dependencies.SessionLocal in _build_test_app()
  Fix 2: Update t2_router_registered_in_api_v1() to handle _IncludedRouter objects
"""
import re
from pathlib import Path

path = Path(r"c:\Users\bhave\GURIQ\backend\_verify_phase25.py")
src = path.read_text(encoding="utf-8")

# ---------------------------------------------------------------------------
# Fix 1: Add core_dependencies.SessionLocal monkeypatch
# ---------------------------------------------------------------------------
old_block_1 = '''    from app.database import base as db_base
    from app.database import session as db_session
    from app.modules.roadmap import persistence
    from app.modules.roadmap.router import router as roadmap_router

    engine = create_engine("sqlite:///:memory:")
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    # Monkeypatch SessionLocal in BOTH the persistence module AND the
    # global app.database.session module so that:
    #   - the router's downstream calls hit the in-memory DB
    #   - get_current_user (which uses app.database.session.SessionLocal)
    #     also hits the in-memory DB
    persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]'''

new_block_1 = '''    from app.core import dependencies as core_dependencies
    from app.database import base as db_base
    from app.database import session as db_session
    from app.modules.roadmap import persistence
    from app.modules.roadmap.router import router as roadmap_router

    engine = create_engine("sqlite:///:memory:")
    db_base.Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    # Monkeypatch SessionLocal in BOTH the persistence module AND the
    # global app.database.session module so that:
    #   - the router's downstream calls hit the in-memory DB
    #   - get_current_user (which uses app.database.session.SessionLocal)
    #     also hits the in-memory DB
    persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    # app.core.dependencies imports SessionLocal at module load time
    # (`from app.database.session import SessionLocal`), so it has its
    # own reference. We must also patch that reference so get_current_user
    # uses the in-memory DB.
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]'''

assert old_block_1 in src, "Fix 1 anchor not found"
src = src.replace(old_block_1, new_block_1, 1)

# ---------------------------------------------------------------------------
# Fix 2: Update t2_router_registered_in_api_v1() to handle _IncludedRouter
# ---------------------------------------------------------------------------
old_block_2 = '''    # The API v1 router must include the roadmap router under /roadmap.
    # When include_router(router, prefix="/roadmap") is called, the
    # routes are added to api_router.routes but their `path` attribute
    # is the route's own path (e.g., "" for the root of the prefix),
    # and the prefix is stored on the route's `prefix` attribute.
    # We check both: routes with path starting with /roadmap, AND
    # routes with prefix /roadmap.
    routes = api_router.routes
    roadmap_routes = []
    for r in routes:
        path = getattr(r, "path", "")
        prefix = getattr(r, "prefix", "")
        if path.startswith("/roadmap") or prefix == "/roadmap":
            roadmap_routes.append((type(r).__name__, path, prefix))

    assert len(roadmap_routes) > 0, (
        f"api_router must include the roadmap router under /roadmap "
        f"prefix. Found routes: "
        f"{[(type(r).__name__, getattr(r, 'path', '?'), getattr(r, 'prefix', '?')) for r in routes]}"
    )

    _ok(
        "roadmap router is an APIRouter and is registered in api_router "
        "under /roadmap prefix"
    )'''

new_block_2 = '''    # The API v1 router must include the roadmap router under /roadmap.
    # When include_router(router, prefix="/roadmap") is called, the
    # routes are added to api_router.routes. In some FastAPI versions
    # these are _IncludedRouter objects (not regular APIRoute objects),
    # which expose their underlying routes via `effective_route_contexts`
    # or `effective_candidates`. We inspect both shapes.
    routes = api_router.routes
    roadmap_routes = []
    for r in routes:
        rtype = type(r).__name__
        path = getattr(r, "path", "")
        prefix = getattr(r, "prefix", "")
        if path.startswith("/roadmap") or prefix == "/roadmap":
            roadmap_routes.append((rtype, path, prefix))
            continue
        # _IncludedRouter: inspect its effective routes.
        if rtype == "_IncludedRouter":
            try:
                for ctx in r.effective_route_contexts:
                    ctx_path = getattr(ctx, "path", "")
                    ctx_prefix = getattr(ctx, "prefix", "")
                    if (
                        ctx_path.startswith("/roadmap")
                        or ctx_prefix == "/roadmap"
                    ):
                        roadmap_routes.append(
                            (rtype, ctx_path, ctx_prefix)
                        )
                        break
            except AttributeError:
                pass

    assert len(roadmap_routes) > 0, (
        f"api_router must include the roadmap router under /roadmap "
        f"prefix. Found routes: "
        f"{[(type(r).__name__, getattr(r, 'path', '?'), getattr(r, 'prefix', '?')) for r in routes]}"
    )

    _ok(
        "roadmap router is an APIRouter and is registered in api_router "
        "under /roadmap prefix"
    )'''

assert old_block_2 in src, "Fix 2 anchor not found"
src = src.replace(old_block_2, new_block_2, 1)

path.write_text(src, encoding="utf-8")
print("Both fixes applied successfully.")
