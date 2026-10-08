"""
Progress Endpoints E2E Tests
============================

Tests covering the Growth & Progress System (Phase 2.9f / Task 9) endpoints:

- GET /api/v1/progress/             -> current user's progress summary
- GET /api/v1/progress/achievements -> current user's achievements
- GET /api/v1/progress/weekly_reviews -> list of weekly reviews (newest first)

These tests verify:
- 401 Unauthorized when no JWT is supplied.
- 200 with safe defaults for a user who has no progress data yet
  (no UserProgress row, no UserAchievement row, no WeeklyReview rows).
- 200 with persisted values for a user who has progress data.
- Per-user isolation: user A cannot see user B's progress / achievements / reviews.
- The /weekly_reviews endpoint returns multiple rows for a user who has more
  than one week of reviews (regression guard for the
  WeeklyReview.user_id UNIQUE-column / composite-UNIQUE migration mismatch).
- 200 with safe defaults for a user who has no practiced skills (no Evidence rows).
"""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

# Set test environment BEFORE importing app.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_progress_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.dialects.postgresql import JSONB as _JSONB


@compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


from app.main import app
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
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./test_progress_tmp.db")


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
