from __future__ import annotations

# Set test environment BEFORE any imports
import os
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-purposes-only"
os.environ["AUTH_COOKIE_SECURE"] = "false"
os.environ["AUTH_COOKIE_SAMESITE"] = "lax"

import os
import sys
from datetime import datetime, timedelta, date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.pool import StaticPool
from sqlalchemy import event


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


# Create test engine (in-memory for isolation)
_test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

# Enable FK constraints
@event.listens_for(_test_engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

# Override the engine in the connection module BEFORE importing app modules
from app.database import connection
connection.engine = _test_engine

# Override the SessionLocal in the session module BEFORE importing app modules
from app.database import session
from sqlalchemy.orm import sessionmaker
session.SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=_test_engine,
    expire_on_commit=False,
)

# Import app modules AFTER setting environment variables and overriding engine/session
from app.database.base import Base
# Import all ORM model modules so that Base.metadata includes the full schema.
import importlib
for _mod in [
    "app.models.user_progress",
    "app.modules.users.models",
    "app.modules.auth.models",
    "app.modules.ai.models",
    "app.modules.missions.models",
    "app.modules.memory.models",
    "app.modules.evaluations.models",
    "app.modules.onboarding.models",
]:
    importlib.import_module(_mod)

# Note: content.models imports tables with PostgreSQL-specific CHECK constraints
# that cannot be created in SQLite. We'll create these tables manually below.
# Also, missions/evaluations modules use JSONB columns that fail in SQLite;
# we create those tables manually too (using TEXT for JSON).

# Create all tables once at session start
# Note: Some tables may have PostgreSQL-only constraints (CHECK with subqueries, JSONB columns)
# For SQLite compatibility, we attempt Base.metadata.create_all() first,
# then manually create any tables that failed due to PostgreSQL-specific features.
try:
    Base.metadata.create_all(_test_engine)
except Exception as e:
    print(f"Warning: Some tables could not be created via metadata: {e}")

# Get the list of tables that were actually created
from sqlalchemy import inspect as sqlalchemy_inspect
created_tables = set(sqlalchemy_inspect(_test_engine).get_table_names())

# Manually create content tables and mission-related tables for SQLite compatibility
# These tables have PostgreSQL-specific features (JSONB columns, CHECK with subqueries)
# that SQLite doesn't support natively.
with _test_engine.connect() as conn:
    # Version tables (use TEXT for JSON instead of JSONB)
    version_table_defs = [
        """CREATE TABLE IF NOT EXISTS skill_version (
            id TEXT PRIMARY KEY,
            skill_identity_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            canonical_hash TEXT NOT NULL,
            content_json TEXT NOT NULL,
            dependency_hashes TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS lesson_version (
            id TEXT PRIMARY KEY,
            lesson_identity_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            canonical_hash TEXT NOT NULL,
            content_json TEXT NOT NULL,
            skill_version_refs TEXT NOT NULL DEFAULT '[]',
            concept_refs TEXT NOT NULL DEFAULT '[]',
            dependency_hashes TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS exercise_version (
            id TEXT PRIMARY KEY,
            exercise_identity_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            canonical_hash TEXT NOT NULL,
            content_json TEXT NOT NULL,
            solution_data TEXT NOT NULL,
            skill_version_refs TEXT NOT NULL DEFAULT '[]',
            lesson_version_ref TEXT,
            dependency_hashes TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL
        )""",
    ]

    # Publication tables (no CHECK constraints with subqueries for SQLite)
    publication_table_defs = [
        """CREATE TABLE IF NOT EXISTS skill_publication (
            id TEXT PRIMARY KEY,
            skill_identity_id TEXT NOT NULL,
            skill_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME
        )""",
        """CREATE TABLE IF NOT EXISTS lesson_publication (
            id TEXT PRIMARY KEY,
            lesson_identity_id TEXT NOT NULL,
            lesson_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME
        )""",
        """CREATE TABLE IF NOT EXISTS exercise_publication (
            id TEXT PRIMARY KEY,
            exercise_identity_id TEXT NOT NULL,
            exercise_version_id TEXT NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
            activated_at DATETIME NOT NULL,
            retired_at DATETIME
        )""",
    ]

    # Evidence table
    evidence_table_def = """CREATE TABLE IF NOT EXISTS evidence (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            exercise_identity_id TEXT NOT NULL,
            exercise_version_id TEXT NOT NULL,
            submission_data TEXT NOT NULL,
            evaluation_result TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            anonymized_at DATETIME
        )"""

    # Mission-related tables (replace JSONB with TEXT for SQLite compat)
    mission_table_defs = [
        """CREATE TABLE IF NOT EXISTS missions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            roadmap_id INTEGER,
            milestone_index INTEGER,
            mission_date DATE NOT NULL,
            mission_type VARCHAR(32) NOT NULL,
            difficulty VARCHAR(32) NOT NULL,
            title VARCHAR(200) NOT NULL,
            description TEXT NOT NULL,
            rationale TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            exercise_version_id TEXT,
            is_completed BOOLEAN NOT NULL DEFAULT 0,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS mission_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            mission_id INTEGER NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'started',
            started_at DATETIME NOT NULL,
            completed_at DATETIME,
            abandoned_at DATETIME,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS reflections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            mission_id INTEGER NOT NULL,
            attempt_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )""",
    ]

    # AI Evaluations table (replace JSONB with TEXT for SQLite compat)
    ai_evaluation_table_def = """CREATE TABLE IF NOT EXISTS ai_evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            mission_attempt_id INTEGER NOT NULL,
            evaluation_type VARCHAR(32) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
            raw_ai_output TEXT NOT NULL,
            validated_output TEXT,
            score INTEGER,
            error_message VARCHAR(500),
            model_version VARCHAR(64) NOT NULL,
            prompt_version VARCHAR(64) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            UNIQUE(mission_attempt_id, evaluation_type)
        )"""

    all_table_defs = version_table_defs + publication_table_defs + mission_table_defs + [evidence_table_def, ai_evaluation_table_def]

    for sql in all_table_defs:
        try:
            conn.execute(text(sql))
        except Exception as e:
            print(f"Warning: Could not create table: {e}")
    conn.commit()

# Import core modules AFTER setting environment variables and overriding engine/session
# Note: app.main is NOT imported here - it's imported in the client fixture
# after we've set SECRET_KEY on all Settings instances
from app.core.security import hash_password, create_access_token
from app.modules.users.models import User
from app.models.user_progress import (
    UserProgress,
    UserAchievement,
    WeeklyReview,
)
from app.core.dependencies import get_db


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def force_mock_provider(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")


def _make_user(db_session, email: str, password: str = "Password123!") -> User:
    """Helper: create a user directly via the test session."""
    user = User(
        email=email,
        password_hash=hash_password(password),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _auth_headers(user: User) -> dict:
    token = create_access_token(subject=str(user.id))
    return {"Authorization": f"Bearer {token}"}


def _add_progress(db_session, user_id: int, **kwargs) -> None:
    db_session.add(UserProgress(user_id=user_id, **kwargs))
    db_session.commit()


def _add_achievements(db_session, user_id: int, unlocked: dict) -> None:
    db_session.add(UserAchievement(user_id=user_id, unlocked=unlocked))
    db_session.commit()


def _add_weekly_reviews(db_session, user_id: int, count: int) -> None:
    base = datetime(2026, 1, 5)  # Monday
    for i in range(count):
        db_session.add(
            WeeklyReview(
                user_id=user_id,
                week_start_date=base + timedelta(weeks=i),
                completed_count=i + 1,
                attempt_count=(i + 1) * 2,
                xp_gained=20 * (i + 1),
                streak_current=i + 1,
                streak_longest=i + 2,
            )
        )
    db_session.commit()


# --------------------------------------------------------------------------- #
# Test database session
# --------------------------------------------------------------------------- #

from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm import Session

TestingSessionLocal = session.SessionLocal


@pytest.fixture(scope="function")
def db_session() -> Session:
    """Clean per-test database session."""
    session = TestingSessionLocal()
    session.begin_nested()  # savepoint for this test
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# Hard-reset rate limiter before each test - import app here to ensure SECRET_KEY is set
@pytest.fixture(scope="function")
def client(db_session) -> TestClient:
    """FastAPI TestClient wired to the in-memory engine via get_db override."""
    from app.core.dependencies import get_db
    import app.core.rate_limiter as rl
    import app.config as config_mod
    import app.database.connection as conn_mod
    import app.database.session as sess_mod
    import app.core.security as sec_mod
    import app.main as main_mod

    rl._rate_limiter = None
    rl.refresh_settings()
    sec_mod.refresh_settings()  # force security module to re-read settings

    # Force-disable rate limiting for non-rate-limit tests
    settings = rl.get_settings()
    try:
        settings.RATE_LIMIT_ENABLED = False
    except Exception:
        pass

    # Explicitly set SECRET_KEY on ALL Settings instances
    # to ensure JWT signing/verification uses the correct secret
    rl_settings = rl.get_settings()
    rl_settings.SECRET_KEY = "test-secret-key-for-testing-purposes-only"
    sec_settings = sec_mod.get_settings()
    sec_settings.SECRET_KEY = "test-secret-key-for-testing-purposes-only"
    main_mod.settings.SECRET_KEY = "test-secret-key-for-testing-purposes-only"

    # Also monkey-patch the secret key getter to always return the test key
    import app.core.security as sec_mod_patch
    sec_mod_patch._get_secret_key = lambda: "test-secret-key-for-testing-purposes-only"

    # Restore in-memory engine
    conn_mod.engine = _test_engine
    sess_mod.SessionLocal = TestingSessionLocal

    # CRITICAL: get_current_user uses SessionLocal imported at the top of
    # app.core.dependencies, which is a DIFFERENT sessionmaker bound to the
    # original sqlite:///./guriq.db engine. Without this patch, authenticated
    # requests look up the user in a separate in-memory database and get 401.
    import app.core.dependencies as deps_mod
    deps_mod.SessionLocal = TestingSessionLocal

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    from app.main import app
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --------------------------------------------------------------------------- #
# /api/v1/progress/  -- get current user's progress summary
# --------------------------------------------------------------------------- #


class TestGetProgress:
    def test_unauthenticated_returns_401(self, client):
        resp = client.get("/api/v1/progress/")
        assert resp.status_code == 401

    def test_user_with_no_progress_returns_200_with_defaults(self, client, db_session):
        """Regression: previously returned 500 because router built
        UserProgressResponse(id=0, ...) which violates schema's id>=1.
        """
        user = _make_user(db_session, "no_progress@test.com")

        resp = client.get("/api/v1/progress/", headers=_auth_headers(user))

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["growth_score"] == 0
        assert body["xp"] == 0
        assert body["level"] == 1
        assert body["current_streak"] == 0
        assert body["longest_streak"] == 0

    def test_user_with_progress_returns_200_with_values(self, client, db_session):
        user = _make_user(db_session, "with_progress@test.com")
        _add_progress(
            db_session,
            user.id,
            growth_score=42,
            xp=150,
            level=3,
            current_streak=5,
            longest_streak=10,
        )

        resp = client.get("/api/v1/progress/", headers=_auth_headers(user))

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["growth_score"] == 42
        assert body["xp"] == 150
        assert body["level"] == 3
        assert body["current_streak"] == 5
        assert body["longest_streak"] == 10

    def test_user_isolation(self, client, db_session):
        """User A's progress must not be visible to user B."""
        a = _make_user(db_session, "alice@test.com")
        b = _make_user(db_session, "bob@test.com")
        _add_progress(db_session, a.id, growth_score=99, xp=9999, level=10)

        resp = client.get("/api/v1/progress/", headers=_auth_headers(b))

        assert resp.status_code == 200, resp.text
        body = resp.json()
        # Bob has no progress row -> defaults, NOT alice's data.
        assert body["growth_score"] == 0
        assert body["xp"] == 0


# --------------------------------------------------------------------------- #
# /api/v1/progress/achievements
# --------------------------------------------------------------------------- #


class TestGetAchievements:
    def test_unauthenticated_returns_401(self, client):
        resp = client.get("/api/v1/progress/achievements")
        assert resp.status_code == 401

    def test_user_with_no_achievements_returns_200_with_empty_map(self, client, db_session):
        """Regression: previously returned 500 because router built
        UserAchievementResponse(id=0, ...) which violates schema's id>=1.
        """
        user = _make_user(db_session, "no_ach@test.com")

        resp = client.get("/api/v1/progress/achievements", headers=_auth_headers(user))

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["unlocked"] == {}

    def test_user_with_achievements_returns_200_with_map(self, client, db_session):
        user = _make_user(db_session, "with_ach@test.com")
        _add_achievements(
            db_session,
            user.id,
            {"first_mission": "2026-01-01T00:00:00", "level_2": "2026-01-02T00:00:00"},
        )

        resp = client.get("/api/v1/progress/achievements", headers=_auth_headers(user))

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["unlocked"] == {
            "first_mission": "2026-01-01T00:00:00",
            "level_2": "2026-01-02T00:00:00",
        }

    def test_user_isolation(self, client, db_session):
        a = _make_user(db_session, "alice_ach@test.com")
        b = _make_user(db_session, "bob_ach@test.com")
        _add_achievements(db_session, a.id, {"secret_key": "2026-01-01T00:00:00"})

        resp = client.get("/api/v1/progress/achievements", headers=_auth_headers(b))

        assert resp.status_code == 200, resp.text
        body = resp.json()
        # Bob has no achievements -> empty map, NOT alice's.
        assert body["unlocked"] == {}


# --------------------------------------------------------------------------- #
# /api/v1/progress/weekly_reviews
# --------------------------------------------------------------------------- #


class TestGetWeeklyReviews:
    def test_unauthenticated_returns_401(self, client):
        resp = client.get("/api/v1/progress/weekly_reviews")
        assert resp.status_code == 401

    def test_user_with_no_reviews_returns_200_with_empty_list(self, client, db_session):
        user = _make_user(db_session, "no_wr@test.com")

        resp = client.get("/api/v1/progress/weekly_reviews", headers=_auth_headers(user))

        assert resp.status_code == 200, resp.text
        assert resp.json() == []

    def test_user_with_reviews_returns_200_with_list(self, client, db_session):
        user = _make_user(db_session, "with_wr@test.com")
        _add_weekly_reviews(db_session, user.id, count=3)

        resp = client.get("/api/v1/progress/weekly_reviews", headers=_auth_headers(user))

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert isinstance(body, list)
        assert len(body) == 3
        # All reviews belong to this user; newest week comes first.
        assert body[0]["week_start_date"] > body[1]["week_start_date"]
        assert body[1]["week_start_date"] > body[2]["week_start_date"]

    def test_user_can_have_multiple_reviews_per_user(self, client, db_session):
        """Regression guard: production migration uses composite UNIQUE
        on (user_id, week_start_date), but the ORM model previously had
        unique=True on WeeklyReview.user_id alone. This test ensures a
        user can have more than one weekly review row.
        """
        user = _make_user(db_session, "multi_wr@test.com")
        _add_weekly_reviews(db_session, user.id, count=5)

        resp = client.get("/api/v1/progress/weekly_reviews", headers=_auth_headers(user))

        assert resp.status_code == 200, resp.text
        assert len(resp.json()) == 5

    def test_user_isolation(self, client, db_session):
        a = _make_user(db_session, "alice_wr@test.com")
        b = _make_user(db_session, "bob_wr@test.com")
        _add_weekly_reviews(db_session, a.id, count=2)

        resp = client.get("/api/v1/progress/weekly_reviews", headers=_auth_headers(b))

        assert resp.status_code == 200, resp.text
        # Bob has no reviews -> empty list, NOT alice's.
        assert resp.json() == []


# --------------------------------------------------------------------------- #
# POST /api/v1/progress/weekly_reviews/generate
# --------------------------------------------------------------------------- #


class TestGenerateWeeklyReview:
    def test_unauthenticated_returns_401(self, client):
        resp = client.post("/api/v1/progress/weekly_reviews/generate", json={})
        assert resp.status_code == 401

    def test_generate_default_week_returns_200(self, client, db_session):
        """Generates review for the most recent completed week (default)."""
        user = _make_user(db_session, "gen_default@test.com")

        resp = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(user),
            json={},
        )

        assert resp.status_code == 200, resp.text
        body = resp.json()
        # Verify response schema
        assert "id" in body and body["id"] >= 1
        assert "week_start_date" in body
        assert "completed_count" in body
        assert body["completed_count"] >= 0
        assert "attempt_count" in body
        assert "xp_gained" in body
        assert "streak_current" in body
        assert "streak_longest" in body
        assert "generated_at" in body

    def test_generate_explicit_week_returns_200(self, client, db_session):
        """Generates review for an explicitly supplied week_start_date."""
        user = _make_user(db_session, "gen_explicit@test.com")

        # Supply a specific week_start_date (ISO format date string)
        # Use a Monday from the past
        target_monday = date(2026, 1, 5)  # Known Monday

        resp = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(user),
            json={"week_start_date": target_monday.isoformat()},
        )

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["id"] >= 1
        assert body["week_start_date"].startswith("2026-01-05")

    def test_generate_invalid_week_start_date_returns_422(self, client, db_session):
        """Invalid date format returns 422."""
        user = _make_user(db_session, "gen_invalid@test.com")

        resp = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(user),
            json={"week_start_date": "not-a-date"},
        )

        assert resp.status_code == 422, resp.text

    def test_generate_future_week_returns_200_with_zero_counts(self, client, db_session):
        """Future week_start_date is accepted but returns zero counts."""
        user = _make_user(db_session, "gen_future@test.com")

        # Try a future date (next Monday)
        future_monday = date.today() + timedelta(days=(7 - date.today().weekday()))

        resp = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(user),
            json={"week_start_date": future_monday.isoformat()},
        )

        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["completed_count"] == 0
        assert body["attempt_count"] == 0
        assert body["xp_gained"] == 0

    def test_repeated_generation_updates_same_review(self, client, db_session):
        """Repeated generation for same user/week reuses/updates existing review."""
        user = _make_user(db_session, "gen_repeat@test.com")

        target_monday = date(2026, 1, 5)

        # First generation
        resp1 = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(user),
            json={"week_start_date": target_monday.isoformat()},
        )
        assert resp1.status_code == 200
        body1 = resp1.json()
        id1 = body1["id"]
        generated_at_1 = body1["generated_at"]

        # Second generation (same week)
        resp2 = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(user),
            json={"week_start_date": target_monday.isoformat()},
        )
        assert resp2.status_code == 200
        body2 = resp2.json()
        id2 = body2["id"]
        generated_at_2 = body2["generated_at"]

        # Same review ID (idempotent)
        assert id1 == id2, "Expected same review ID for idempotent generation"
        # generated_at should be updated
        assert generated_at_2 >= generated_at_1

    def test_user_isolation_generate(self, client, db_session):
        """User A cannot generate a review for User B."""
        a = _make_user(db_session, "alice_gen@test.com")
        b = _make_user(db_session, "bob_gen@test.com")

        target_monday = date(2026, 1, 5)

        # User A generates a review
        resp = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(a),
            json={"week_start_date": target_monday.isoformat()},
        )
        assert resp.status_code == 200

        # User B should have no reviews (not see A's)
        resp = client.get(
            "/api/v1/progress/weekly_reviews",
            headers=_auth_headers(b),
        )
        assert resp.status_code == 200
        assert resp.json() == [], "User B should not see User A's review"

    def test_get_endpoints_remain_read_only(self, client, db_session):
        """GET endpoints do not create reviews; only POST generates."""
        user = _make_user(db_session, "gen_readonly@test.com")

        # Before GET, no reviews
        resp = client.get(
            "/api/v1/progress/weekly_reviews",
            headers=_auth_headers(user),
        )
        assert resp.status_code == 200
        assert resp.json() == []

        # GET specific week also returns 404 (no review)
        # Note: Jan 5 2026 is Monday of ISO week 2 (week 1 starts Dec 29, 2025)
        resp = client.get(
            "/api/v1/progress/weekly_reviews/2026_2",
            headers=_auth_headers(user),
        )
        assert resp.status_code == 404

        # After POST, GET returns the review
        target_monday = date(2026, 1, 5)
        resp = client.post(
            "/api/v1/progress/weekly_reviews/generate",
            headers=_auth_headers(user),
            json={"week_start_date": target_monday.isoformat()},
        )
        assert resp.status_code == 200, f"POST failed: {resp.text}"
        # Commit so get_current_user's separate session can see the review
        db_session.commit()

        # GET list now returns 1
        resp = client.get(
            "/api/v1/progress/weekly_reviews",
            headers=_auth_headers(user),
        )
        assert resp.status_code == 200
        assert len(resp.json()) == 1

        # GET by week returns the review
        # Note: Jan 5 2026 is Monday of ISO week 2
        resp = client.get(
            "/api/v1/progress/weekly_reviews/2026_2",
            headers=_auth_headers(user),
        )
        assert resp.status_code == 200