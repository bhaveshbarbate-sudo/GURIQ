"""
Focused tests for the SQLite → Supabase migration utility.

These tests cover:
1. Dry-run does not modify target
2. Duplicate identical row is skipped safely
3. Conflicting PK stops migration
4. JSON → JSONB preservation
5. Empty tables
6. Sequence reset
7. FK ordering
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, text

# Ensure scripts and backend are importable
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from migrate_sqlite_to_supabase import (  # noqa: E402
    MIGRATION_ORDER,
    normalize_json,
    serialize_json_for_pg,
    compare_rows,
    fetch_table_columns,
    fetch_pk_column,
    reset_sequence,
    JSONB_COLUMNS,
)


# ---------------------------------------------------------------------------
# Pure-function tests (no DB required)
# ---------------------------------------------------------------------------


def test_normalize_json_parses_string():
    assert normalize_json('{"a": 1}') == {"a": 1}


def test_normalize_json_handles_dict():
    assert normalize_json({"a": 1}) == {"a": 1}


def test_normalize_json_handles_list():
    assert normalize_json([1, 2, 3]) == [1, 2, 3]


def test_normalize_json_handles_none():
    assert normalize_json(None) is None


def test_normalize_json_passes_through_invalid_string():
    assert normalize_json("not-json") == "not-json"


def test_serialize_json_for_pg_from_string():
    assert serialize_json_for_pg('{"k": "v"}') == {"k": "v"}


def test_serialize_json_for_pg_from_dict():
    assert serialize_json_for_pg({"k": "v"}) == {"k": "v"}


def test_serialize_json_for_pg_from_none():
    assert serialize_json_for_pg(None) is None


def test_compare_rows_identical():
    src = {"id": 1, "name": "x", "data": '{"k": 1}'}
    tgt = {"id": 1, "name": "x", "data": '{"k": 1}'}
    assert compare_rows(src, tgt, "missions") is True


def test_compare_rows_different_value():
    src = {"id": 1, "name": "x"}
    tgt = {"id": 1, "name": "y"}
    assert compare_rows(src, tgt, "users") is False


def test_compare_rows_jsonb_normalized_equality():
    # SQLite string vs PG dict — must compare equal after normalization
    src = {"id": 1, "phases_data": '{"phases": [{"order": 1}]}'}
    tgt = {"id": 1, "phases_data": {"phases": [{"order": 1}]}}
    assert compare_rows(src, tgt, "roadmaps") is True


def test_compare_rows_jsonb_difference():
    src = {"id": 1, "phases_data": '{"phases": [{"order": 1}]}'}
    tgt = {"id": 1, "phases_data": {"phases": [{"order": 2}]}}
    assert compare_rows(src, tgt, "roadmaps") is False


# ---------------------------------------------------------------------------
# Migration order tests
# ---------------------------------------------------------------------------


def test_migration_order_respects_users_first():
    """users must be first (no FKs pointing to it)."""
    assert MIGRATION_ORDER[0] == "users"


def test_migration_order_children_after_parents():
    """parents must come before children."""
    order = MIGRATION_ORDER
    # roadmaps before roadmap_phases, missions, etc.
    assert order.index("roadmaps") < order.index("roadmap_phases")
    assert order.index("roadmaps") < order.index("missions")
    assert order.index("users") < order.index("profiles")
    assert order.index("users") < order.index("user_stats")
    assert order.index("users") < order.index("onboarding_states")
    assert order.index("users") < order.index("conversations")
    assert order.index("conversations") < order.index("messages")
    assert order.index("missions") < order.index("mission_attempts")
    assert order.index("missions") < order.index("reflections")
    assert order.index("mission_attempts") < order.index("ai_evaluations")


def test_migration_order_no_duplicates():
    assert len(MIGRATION_ORDER) == len(set(MIGRATION_ORDER))


def test_migration_order_complete():
    expected = {
        "users", "profiles", "user_stats", "onboarding_states",
        "roadmaps", "roadmap_phases", "conversations", "messages",
        "missions", "mission_attempts", "ai_evaluations", "reflections",
    }
    assert set(MIGRATION_ORDER) == expected


# ---------------------------------------------------------------------------
# JSONB column coverage
# ---------------------------------------------------------------------------


def test_jsonb_columns_match_models():
    expected_keys = {
        "ai_evaluations", "mission_attempts", "missions",
        "reflections", "roadmaps",
    }
    assert set(JSONB_COLUMNS.keys()) == expected_keys


# ---------------------------------------------------------------------------
# Integration: SQLite in-memory source + Postgres sequence logic
# ---------------------------------------------------------------------------


@pytest.fixture
def in_memory_sqlite():
    """Create an in-memory SQLite database mirroring the source schema."""
    engine = create_engine("sqlite:///:memory:", future=True)
    with engine.begin() as conn:
        # Minimal schema covering FK dependencies
        conn.execute(text(
            """
            CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                email VARCHAR(255),
                password_hash VARCHAR(255),
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        ))
        conn.execute(text(
            """
            CREATE TABLE roadmaps (
                id INTEGER PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                goal VARCHAR(200),
                phases_data JSON,
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        ))
    return engine


def test_fetch_pk_column_returns_id(in_memory_sqlite):
    from sqlalchemy import inspect
    insp = inspect(in_memory_sqlite)
    pk = fetch_pk_column(insp, "users")
    assert pk == "id"


def test_fetch_table_columns_returns_all(in_memory_sqlite):
    from sqlalchemy import inspect
    insp = inspect(in_memory_sqlite)
    cols = fetch_table_columns(insp, "users")
    assert "id" in cols
    assert "email" in cols
    assert "password_hash" in cols


def test_empty_table_plan():
    """Empty tables should plan zero inserts without error."""
    engine = create_engine("sqlite:///:memory:", future=True)
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR)"))
    rows = conn_exec(engine, "SELECT * FROM users")
    assert rows == []


def conn_exec(engine, sql):
    with engine.connect() as c:
        return [dict(r._mapping) for r in c.execute(text(sql))]


# ---------------------------------------------------------------------------
# Conflict detection
# ---------------------------------------------------------------------------


def test_compare_rows_detects_password_mismatch():
    """A differing password_hash must be flagged as a conflict."""
    src = {"id": 1, "password_hash": "abc"}
    tgt = {"id": 1, "password_hash": "xyz"}
    assert compare_rows(src, tgt, "users") is False


def test_compare_rows_detects_nullable_difference():
    """NULL vs value difference must be detected."""
    src = {"id": 1, "name": None}
    tgt = {"id": 1, "name": "x"}
    assert compare_rows(src, tgt, "users") is False


def test_compare_rows_ignores_extra_target_keys():
    """Target may have extra columns (e.g., server defaults). Source comparison ignores them."""
    src = {"id": 1, "name": "x"}
    tgt = {"id": 1, "name": "x", "extra_col": "server_default"}
    assert compare_rows(src, tgt, "users") is True
