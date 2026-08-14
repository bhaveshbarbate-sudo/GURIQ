"""
Fix t68: Override users/service.py's SessionLocal reference in _build_test_app.

The users/service.py module does:
    from app.database.session import SessionLocal

This captures a reference to the original SessionLocal at import time.
When the test app does `db_session.SessionLocal = TestSession`, it only
changes the attribute on the db_session module, not the reference already
captured by users/service.py.

This script adds the necessary override to _build_test_app.
"""
import re

path = r"c:\Users\bhave\GURIQ\backend\_verify_phase29c.py"

with open(path, "r", encoding="utf-8") as f:
    content = f.read()

# Add the users_service import and SessionLocal override.
# Insert after the existing core_dependencies import line.
old_imports = """    from app.modules.roadmap import persistence as roadmap_persistence
    from app.modules.roadmap.router import router as roadmap_router"""

new_imports = """    from app.modules.roadmap import persistence as roadmap_persistence
    from app.modules.roadmap.router import router as roadmap_router
    from app.modules.users import service as users_service"""

assert old_imports in content, "Could not find imports block"
content = content.replace(old_imports, new_imports, 1)

# Add the users_service.SessionLocal override after the existing overrides.
old_overrides = """    missions_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    roadmap_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    evaluations_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]"""

new_overrides = """    missions_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    roadmap_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    evaluations_persistence.SessionLocal = TestSession  # type: ignore[assignment]
    db_session.SessionLocal = TestSession  # type: ignore[assignment]
    core_dependencies.SessionLocal = TestSession  # type: ignore[assignment]
    # users/service.py captured SessionLocal at import time via
    # `from app.database.session import SessionLocal`, so we must
    # also rebind it on the users_service module to point at TestSession.
    users_service.SessionLocal = TestSession  # type: ignore[assignment]"""

assert old_overrides in content, "Could not find overrides block"
content = content.replace(old_overrides, new_overrides, 1)

with open(path, "w", encoding="utf-8") as f:
    f.write(content)

print("SUCCESS: users_service.SessionLocal override added to _build_test_app")
