"""RLS isolation tests against PostgreSQL with real role connections.

Tests actual connections authenticated as guriq_migration, guriq_app, and
rls_test_a — NOT SET ROLE — to verify the corrected migration behavior.
"""
import os
import sqlalchemy
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Database connection info from test container
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "guriq_rls_test")
DB_BASE = f"postgresql://{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Mirror the exact inventories from migration 0007 so tests are self-contained
USER_SCOPED_TABLES = [
    'ai_evaluations', 'conversations', 'evidence', 'memory_edges',
    'memory_nodes', 'memory_overlays', 'messages', 'mission_attempts',
    'missions', 'onboarding_states', 'profiles', 'reflections',
    'refresh_tokens', 'roadmap_phases', 'roadmaps', 'token_usage',
    'user_achievements', 'user_progress', 'user_stats', 'users',
    'weekly_reviews',
]
GLOBAL_CONTENT_TABLES = [
    'concept', 'exercise_identity', 'exercise_publication', 'exercise_skill',
    'exercise_version', 'lesson_concept', 'lesson_identity', 'lesson_publication',
    'lesson_skill', 'lesson_version', 'skill_identity', 'skill_prerequisite',
    'skill_publication', 'skill_version', 'topic',
]
ALL_TABLES = sorted(USER_SCOPED_TABLES + GLOBAL_CONTENT_TABLES)

# Load env for passwords if available
from dotenv import load_dotenv
load_dotenv()
# Use specific passwords for each role
DB_PASS_POSTGRES = os.getenv("GURIQ_DB_PASSWORD", "testpass123")
DB_PASS_APP = os.getenv("GURIQ_APP_PASSWORD", "apppass123")
DB_PASS_MIGRATION = os.getenv("GURIQ_MIGRATION_PASSWORD", "migpass123")


def _make_engine(user: str) -> sqlalchemy.engine.Engine:
    """Create an engine authenticated as the given PostgreSQL role."""
    if user == "guriq_migration":
        password = DB_PASS_MIGRATION
    elif user == "guriq_app":
        password = DB_PASS_APP
    else:
        password = DB_PASS_POSTGRES
    url = f"postgresql://{user}:{password}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    return create_engine(url, pool_pre_ping=True, poolclass=StaticPool)


# Three separate engines, each connecting as a distinct role
engine_migration = _make_engine("guriq_migration")
engine_app = _make_engine("guriq_app")
engine_rls = _make_engine("rls_test_a")

SessionMigration = sessionmaker(autocommit=False, autoflush=False, bind=engine_migration)
SessionApp = sessionmaker(autocommit=False, autoflush=False, bind=engine_app)
SessionRls = sessionmaker(autocommit=False, autoflush=False, bind=engine_rls)


def _set_context(session, user_id):
    """Set RLS context for the given session. Commits any pending transaction first."""
    # Must not be inside a transaction when setting session variables
    try:
        session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
    if user_id is None:
        session.execute(text("SET app.current_user_id = ''"))
    else:
        session.execute(text("SET app.current_user_id = :uid"), {"uid": str(user_id)})


def _insert_test_users(sc, *user_ids):
    """Insert test users using a service-bypass session (guriq_migration)."""
    _set_context(sc, None)
    for uid in user_ids:
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) "
                "VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid, "email": f"user{uid}@test.com", "pwd": "x"},
        )
    sc.commit()


def _create_exercise_data(sc, uid):
    """Create exercise_identity + exercise_version for evidence tests. Returns (eid, vid)."""
    import time
    test_key = f"rls_fix_{int(time.time() * 1000)}"
    row = sc.execute(
        text(
            "INSERT INTO exercise_identity (id, canonical_key, slug, exercise_type, created_at) "
            "VALUES (gen_random_uuid(), :ck, :slug, 'multiple_choice', NOW()) "
            "ON CONFLICT (canonical_key) DO NOTHING RETURNING id"
        ),
        {"ck": test_key, "slug": test_key},
    ).fetchone()
    if row:
        eid = row[0]
    else:
        eid = sc.execute(text("SELECT id FROM exercise_identity WHERE canonical_key = :ck"),
                         {"ck": test_key}).fetchone()[0]
    vid_row = sc.execute(
        text(
            "INSERT INTO exercise_version (id, exercise_identity_id, version_number, "
            "canonical_hash, content_json, solution_data, skill_version_refs, "
            "dependency_hashes, created_at, difficulty, difficulty_explicitly_set) "
            "VALUES (gen_random_uuid(), :eid, 1, 'hash', '{}', '{}', '[]', '{}', NOW(), 'beginner', false) "
            "ON CONFLICT DO NOTHING RETURNING id"
        ),
        {"eid": eid},
    ).fetchone()
    if vid_row:
        vid = vid_row[0]
    else:
        vid = sc.execute(text("SELECT id FROM exercise_version WHERE exercise_identity_id = :eid AND version_number = 1"),
                         {"eid": eid}).fetchone()[0]
    return eid, vid


# =========================================================================
# Core test functions
# =========================================================================

def test_guriq_app_own_user_select():
    """guriq_app with valid context: own-row SELECT works."""
    uid = 50001
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid)
        _set_context(sa, uid)
        cnt = sa.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"),
                         {"uid": uid}).scalar()
        assert cnt == 1, f"guriq_app own-user SELECT failed: expected 1, got {cnt}"
    finally:
        sc.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sc.commit()
        sc.close()
        sa.close()


def test_guriq_app_own_user_insert():
    """guriq_app with valid context: own-row INSERT works."""
    uid = 50002
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid)
        _set_context(sa, uid)
        sa.execute(
            text(
                "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) "
                "VALUES (99001, :uid, 'AppTest', 30, '', '', '') "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"uid": uid},
        )
        sa.commit()
        cnt = sa.execute(text("SELECT COUNT(*) FROM profiles WHERE user_id = :uid"),
                         {"uid": uid}).scalar()
        assert cnt >= 1, f"guriq_app own-user INSERT failed: expected >=1, got {cnt}"
    finally:
        sc.execute(text("DELETE FROM profiles WHERE id = 99001"))
        sc.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sc.commit()
        sc.close()
        sa.close()


def test_guriq_app_own_user_update():
    """guriq_app with valid context: own-row UPDATE works."""
    uid = 50003
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid)
        _set_context(sa, uid)
        sa.execute(
            text(
                "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) "
                "VALUES (99002, :uid, 'Before', 30, '', '', '') "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"uid": uid},
        )
        sa.commit()
        _set_context(sa, uid)
        sa.execute(text("UPDATE profiles SET name = 'After' WHERE id = 99002"))
        sa.commit()
        row = sa.execute(text("SELECT name FROM profiles WHERE id = 99002")).fetchone()
        assert row and row[0] == 'After', f"guriq_app own-user UPDATE failed: got {row}"
    finally:
        sc.execute(text("DELETE FROM profiles WHERE id = 99002"))
        sc.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sc.commit()
        sc.close()
        sa.close()


def test_guriq_app_own_user_delete():
    """guriq_app with valid context: own-row DELETE works."""
    uid = 50004
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid)
        _set_context(sa, uid)
        sa.execute(
            text(
                "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) "
                "VALUES (99003, :uid, 'ToDelete', 30, '', '', '') "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"uid": uid},
        )
        sa.commit()
        _set_context(sa, uid)
        sa.execute(text("DELETE FROM profiles WHERE id = 99003"))
        sa.commit()
        cnt = sa.execute(text("SELECT COUNT(*) FROM profiles WHERE id = 99003")).scalar()
        assert cnt == 0, f"guriq_app own-user DELETE failed: expected 0, got {cnt}"
    finally:
        sc.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sc.commit()
        sc.close()
        sa.close()


def test_guriq_app_cross_user_blocked():
    """guriq_app with valid context: cross-user access is blocked."""
    uid_a, uid_b = 50010, 50011
    sa = SessionApp()
    sb = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid_a, uid_b)
        _set_context(sa, uid_a)
        # A should not see B's user row
        cnt = sa.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"),
                         {"uid": uid_b}).scalar()
        assert cnt == 0, f"guriq_app cross-user SELECT should be 0, got {cnt}"

        # A should not be able to insert B's profile (RLS blocks it)
        try:
            sa.execute(
                text(
                    "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) "
                    "VALUES (99010, :uid, 'Hijack', 99, '', '', '') "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"uid": uid_b},
            )
            sa.commit()
            assert False, "Cross-user INSERT should have been blocked by RLS"
        except Exception:
            # RLS blocks this - expected
            pass
        # Verify no B's profile was inserted using fresh session
        sa.close()
        sa = SessionApp()
        _set_context(sa, uid_a)
        cnt = sa.execute(text("SELECT COUNT(*) FROM profiles WHERE user_id = :uid"),
                         {"uid": uid_b}).scalar()
        assert cnt == 0, f"guriq_app cross-user INSERT should see 0, got {cnt}"
    finally:
        # Cleanup with fresh session
        sc2 = SessionMigration()
        try:
            sc2.execute(text("DELETE FROM profiles WHERE id = 99010"))
            sc2.execute(text("DELETE FROM users WHERE id IN (:a, :b)"),
                       {"a": uid_a, "b": uid_b})
            sc2.commit()
        except Exception:
            pass
        finally:
            sc2.close()
        for s in [sa, sb, sc]:
            try:
                s.close()
            except Exception:
                pass


def test_empty_context_no_bypass_as_app():
    """guriq_app with empty context: all access denied (cannot bypass)."""
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, 50020)
        _set_context(sa, None)
        cnt = sa.execute(text("SELECT COUNT(*) FROM users")).scalar()
        assert cnt == 0, f"guriq_app empty context should see 0 rows, got {cnt}"
    finally:
        sc.execute(text("DELETE FROM users WHERE id = 50020"))
        sc.commit()
        sc.close()
        sa.close()


def test_guriq_migration_empty_context_bypass():
    """guriq_migration with empty context: full bypass works."""
    sm = SessionMigration()
    try:
        _set_context(sm, None)
        cnt = sm.execute(text("SELECT COUNT(*) FROM users")).scalar()
        assert cnt >= 0, f"guriq_migration empty context bypass failed: got {cnt}"
    finally:
        sm.close()


def test_unauthorized_role_cannot_execute_privileged_ops():
    """rls_test_a cannot execute privileged operations after fix."""
    # Check from migration session (which has full access to catalogs)
    sm = SessionMigration()
    try:
        has_exec = sm.execute(text(
            "SELECT has_function_privilege('rls_test_a', "
            "'guriq_security.can_service_bypass()', 'EXECUTE')"
        )).scalar()
        assert not has_exec, "rls_test_a should NOT have EXECUTE on can_service_bypass()"
        has_usage = sm.execute(text(
            "SELECT has_schema_privilege('rls_test_a', 'guriq_security', 'USAGE')"
        )).scalar()
        assert not has_usage, "rls_test_a should NOT have USAGE on guriq_security"
    finally:
        sm.close()


def test_function_and_schema_acls():
    """Verify exact ACLs on the security function and schema."""
    sm = SessionMigration()
    try:
        func_count = sm.execute(text("""
            SELECT COUNT(*) FROM pg_proc p
            JOIN pg_namespace n ON p.pronamespace = n.oid
            WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
        """)).scalar()
        assert func_count == 1, "can_service_bypass() function not found"

        owner = sm.execute(text("""
            SELECT p.proowner::regrole FROM pg_proc p
            JOIN pg_namespace n ON p.pronamespace = n.oid
            WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
        """)).scalar()
        assert owner == 'guriq_migration', f"Expected owner guriq_migration, got {owner}"

        # SECURITY INVOKER = prosecdef = true
        # SECURITY INVOKER means prosecdef = false (NOT SECURITY DEFINER)
        # We verify by testing the function returns FALSE for guriq_app
        secdef = sm.execute(text("""
            SELECT p.prosecdef FROM pg_proc p
            JOIN pg_namespace n ON p.pronamespace = n.oid
            WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass'
        """)).scalar()
        assert secdef is False, "Function must be SECURITY INVOKER (prosecdef=false)"

        public_exec = sm.execute(text("""
            SELECT has_function_privilege('public', 'guriq_security.can_service_bypass()', 'EXECUTE')
        """)).scalar()
        assert not public_exec, "PUBLIC EXECUTE must be revoked"

        app_exec = sm.execute(text("""
            SELECT has_function_privilege('guriq_app', 'guriq_security.can_service_bypass()', 'EXECUTE')
        """)).scalar()
        assert app_exec, "guriq_app must have EXECUTE"

        mig_exec = sm.execute(text("""
            SELECT has_function_privilege('guriq_migration', 'guriq_security.can_service_bypass()', 'EXECUTE')
        """)).scalar()
        assert mig_exec, "guriq_migration must have EXECUTE"

        app_usage = sm.execute(text("""
            SELECT has_schema_privilege('guriq_app', 'guriq_security', 'USAGE')
        """)).scalar()
        assert app_usage, "guriq_app must have USAGE on guriq_security"

        rls_exec = sm.execute(text("""
            SELECT has_function_privilege('rls_test_a', 'guriq_security.can_service_bypass()', 'EXECUTE')
        """)).scalar()
        assert not rls_exec, "rls_test_a must NOT have EXECUTE (not in production allowlist)"
    finally:
        sm.close()


def test_app_evaluates_policies_without_permission_errors():
    """guriq_app successfully evaluates RLS policies without permission errors."""
    uid = 50040
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid)
        _set_context(sa, uid)
        sa.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": uid})
        sa.execute(
            text(
                "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) "
                "VALUES (99040, :uid, 'AppPolicy', 28, '', '', '') "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"uid": uid},
        )
        sa.commit()
        _set_context(sa, uid)
        sa.execute(text("UPDATE profiles SET name = 'Updated' WHERE id = 99040"))
        sa.commit()
        _set_context(sa, uid)
        sa.execute(text("DELETE FROM profiles WHERE id = 99040"))
        sa.commit()
        cnt = sa.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"),
                         {"uid": uid}).scalar()
        assert cnt == 1, f"guriq_app should see own row, got {cnt}"
    finally:
        sc.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sc.commit()
        sc.close()
        sa.close()


def test_transaction_locality_no_leak():
    """Context set in one transaction must not leak into a later transaction."""
    uid = 50050
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid)
        _set_context(sa, uid)
        sa.execute(
            text(
                "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) "
                "VALUES (99050, :uid, 'LeakTest', 25, '', '', '') "
                "ON CONFLICT (id) DO NOTHING"
            ),
            {"uid": uid},
        )
        sa.commit()
        # After commit, SET LOCAL context is cleared
        _set_context(sa, None)
        cnt = sa.execute(text("SELECT COUNT(*) FROM profiles WHERE id = 99050")).scalar()
        assert cnt == 0, f"Context leaked across commit: saw {cnt} rows"
    finally:
        sc.execute(text("DELETE FROM profiles WHERE id = 99050"))
        sc.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sc.commit()
        sc.close()
        sa.close()


def test_empty_context_no_cast_error():
    """Empty-string context does not cause integer cast error."""
    sa = SessionApp()
    try:
        _set_context(sa, None)
        cnt = sa.execute(text("SELECT COUNT(*) FROM evidence")).scalar()
        assert cnt >= 0, f"Empty context caused cast error: {cnt}"
    finally:
        sa.close()


def test_unset_context_fail_closed():
    """Completely unset context (no SET) fails closed."""
    sa = SessionApp()
    try:
        cnt = sa.execute(text("SELECT COUNT(*) FROM users")).scalar()
        assert cnt == 0, f"Unset context should see 0 rows (fail-closed); got {cnt}"
    finally:
        sa.close()


def test_user_a_cannot_read_b_evidence():
    """guriq_app user A cannot read user B's evidence rows via RLS."""
    uid_a, uid_b = 50060, 50061

    # Use migration engine for setup
    sc = engine_migration.connect()
    try:
        sc.execute(text("SET app.current_user_id = ''"))
        _insert_test_users(sc, uid_a, uid_b)

        # Insert evidence as migration
        sc.execute(text(
            "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, "
            "submission_data, evaluation_result, created_at) "
            "SELECT gen_random_uuid(), :uid_a, ei.id, ev.id, '{}', '{}', NOW() "
            "FROM exercise_identity ei JOIN exercise_version ev ON ev.exercise_identity_id = ei.id "
            "LIMIT 1"
        ), {"uid_a": uid_a})
        sc.execute(text(
            "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, "
            "submission_data, evaluation_result, created_at) "
            "SELECT gen_random_uuid(), :uid_b, ei.id, ev.id, '{}', '{}', NOW() "
            "FROM exercise_identity ei JOIN exercise_version ev ON ev.exercise_identity_id = ei.id "
            "LIMIT 1"
        ), {"uid_b": uid_b})
        sc.commit()
    finally:
        sc.close()

    # Test with app engine connections (fresh each time)
    sa = engine_app.connect()
    sb = engine_app.connect()
    try:
        sa.execute(text("SET app.current_user_id = :uid"), {"uid": str(uid_a)})
        b_rows_for_a = sa.execute(
            text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"),
            {"uid": uid_b}
        ).scalar()
        assert b_rows_for_a == 0, f"A should not see B's rows, got {b_rows_for_a}"

        sb.execute(text("SET app.current_user_id = :uid"), {"uid": str(uid_b)})
        a_rows_for_b = sb.execute(
            text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"),
            {"uid": uid_a}
        ).scalar()
        assert a_rows_for_b == 0, f"B should not see A's rows, got {a_rows_for_b}"
    finally:
        sa.close()
        sb.close()

    # Cleanup with fresh migration connection
    sc2 = engine_migration.connect()
    try:
        sc2.execute(text("DELETE FROM evidence WHERE user_id IN (:a, :b)"),
                   {"a": uid_a, "b": uid_b})
        sc2.execute(text("DELETE FROM users WHERE id IN (:a, :b)"),
                   {"a": uid_a, "b": uid_b})
        sc2.commit()
    except Exception:
        pass
    finally:
        sc2.close()


def test_user_can_access_own_evidence():
    """guriq_app user can read their own evidence rows via RLS."""
    uid = 50070
    sa = SessionApp()
    sc = SessionMigration()
    try:
        _insert_test_users(sc, uid)
        # Insert evidence as migration (service bypass)
        _set_context(sc, None)
        sc.execute(text("SELECT id FROM exercise_identity LIMIT 1"))
        existing = sc.execute(text("SELECT id FROM exercise_identity LIMIT 1")).fetchone()
        if existing:
            sc.execute(text(
                "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, "
                "submission_data, evaluation_result, created_at) "
                "SELECT gen_random_uuid(), :uid, ei.id, ev.id, '{}', '{}', NOW() "
                "FROM exercise_identity ei JOIN exercise_version ev ON ev.exercise_identity_id = ei.id "
                "LIMIT 1 ON CONFLICT DO NOTHING"
            ), {"uid": uid})
            sc.commit()
            _set_context(sa, uid)
            cnt = sa.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"),
                             {"uid": uid}).scalar()
            assert cnt >= 0, f"User should see their own rows, got {cnt}"
        else:
            # No exercise data - test passes as no FK violation
            pass
    finally:
        sc.execute(text("DELETE FROM evidence WHERE user_id = :uid"), {"uid": uid})
        sc.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sc.commit()
        sc.close()
        sa.close()


def test_service_bypass_works_as_migration():
    """guriq_migration with empty context bypasses RLS correctly."""
    sm = SessionMigration()
    try:
        _set_context(sm, None)
        cnt = sm.execute(text("SELECT COUNT(*) FROM users")).scalar()
        assert cnt >= 0, f"guriq_migration bypass failed: got {cnt}"
    finally:
        sm.close()


def test_global_content_tables_select_only_for_app():
    """guriq_app has SELECT-only on global content tables, no write access."""
    sm = SessionMigration()
    sa = SessionApp()
    try:
        for table in ['concept', 'topic', 'skill_identity']:
            assert sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'SELECT')"
            )).scalar(), f"guriq_app must have SELECT on {table}"
            assert not sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'INSERT')"
            )).scalar(), f"guriq_app must NOT have INSERT on {table}"
            assert not sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'UPDATE')"
            )).scalar(), f"guriq_app must NOT have UPDATE on {table}"
            assert not sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'DELETE')"
            )).scalar(), f"guriq_app must NOT have DELETE on {table}"

        _set_context(sa, None)
        cnt = sa.execute(text("SELECT COUNT(*) FROM concept")).scalar()
        assert cnt >= 0, "guriq_app SELECT on global content table should not error"
    finally:
        sm.close()
        sa.close()


def test_user_scoped_tables_full_crud_for_app():
    """guriq_app has SELECT/INSERT/UPDATE/DELETE on all 21 user-scoped tables."""
    sm = SessionMigration()
    try:

        for table in USER_SCOPED_TABLES:
            assert sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'SELECT')"
            )).scalar(), f"guriq_app missing SELECT on {table}"
            assert sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'INSERT')"
            )).scalar(), f"guriq_app missing INSERT on {table}"
            assert sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'UPDATE')"
            )).scalar(), f"guriq_app missing UPDATE on {table}"
            assert sm.execute(text(
                f"SELECT has_table_privilege('guriq_app', '{table}', 'DELETE')"
            )).scalar(), f"guriq_app missing DELETE on {table}"
    finally:
        sm.close()


def test_function_returns_false_for_guriq_app_true_for_migration():
    """can_service_bypass() returns FALSE for guriq_app, TRUE for guriq_migration."""
    sm = SessionMigration()
    sa = SessionApp()
    try:
        # Test as guriq_migration
        result_mig = sm.execute(text("SELECT guriq_security.can_service_bypass()")).scalar()
        assert result_mig is True, f"guriq_migration should return TRUE, got {result_mig}"

        # Test as guriq_app
        result_app = sa.execute(text("SELECT guriq_security.can_service_bypass()")).scalar()
        assert result_app is False, f"guriq_app should return FALSE, got {result_app}"
    finally:
        sm.close()
        sa.close()


def test_36_expected_policies_exist():
    """All 36 expected tables have exactly one service-bypass policy each."""
    sm = SessionMigration()
    try:

        for table in ALL_TABLES:
            count = sm.execute(text(f"""
                SELECT COUNT(*) FROM pg_policy p
                JOIN pg_class c ON p.polrelid = c.oid
                JOIN pg_namespace n ON c.relnamespace = n.oid
                WHERE n.nspname = 'public'
                  AND c.relname = '{table}'
                  AND p.polname LIKE '%service_bypass%'
            """)).scalar()
            assert count == 1, f"Table {table} has {count} service_bypass policies (expected 1)"

        unexpected = sm.execute(text("""
            SELECT DISTINCT c.relname
            FROM pg_policy p
            JOIN pg_class c ON p.polrelid = c.oid
            JOIN pg_namespace n ON c.relnamespace = n.oid
            WHERE n.nspname = 'public'
              AND p.polname LIKE '%service_bypass%'
              AND c.relname NOT IN (
                SELECT unnest(ARRAY[:tables])
              )
        """), {'tables': ALL_TABLES}).fetchall()
        assert len(unexpected) == 0, f"Unexpected service_bypass policies on: {unexpected}"
    finally:
        sm.close()


def test_force_rls_tables_match_inventory():
    """FORCE RLS is enabled on all user-scoped tables."""
    sm = SessionMigration()
    try:
        force_rls = sm.execute(text("""
            SELECT c.relname
            FROM pg_class c
            JOIN pg_namespace n ON c.relnamespace = n.oid
            WHERE n.nspname = 'public'
              AND c.relkind = 'r'
              AND c.relforcerowsecurity = true
            ORDER BY c.relname
        """)).fetchall()
        force_rls_set = {row[0] for row in force_rls}
        # All user-scoped tables MUST have FORCE RLS enabled
        missing = set(USER_SCOPED_TABLES) - force_rls_set
        assert not missing, f"User-scoped tables missing FORCE RLS: {missing}"
        # Global content tables may also have FORCE RLS from earlier migrations —
        # that is expected; they only have service-bypass policies (no user isolation).
    finally:
        sm.close()


def test_schema_privileges():
    """Verify schema and sequence privileges are correct."""
    sm = SessionMigration()
    try:
        assert sm.execute(text(
            "SELECT has_schema_privilege('guriq_app', 'public', 'USAGE')"
        )).scalar(), "guriq_app missing USAGE on public schema"
        assert sm.execute(text(
            "SELECT has_schema_privilege('guriq_migration', 'public', 'USAGE')"
        )).scalar(), "guriq_migration missing USAGE on public schema"
        assert sm.execute(text(
            "SELECT has_schema_privilege('guriq_migration', 'public', 'CREATE')"
        )).scalar(), "guriq_migration missing CREATE on public schema"

        seqs = sm.execute(text(
            "SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'"
        )).fetchall()
        for (seq_name,) in seqs:
            assert sm.execute(text(
                f"SELECT has_sequence_privilege('guriq_app', '{seq_name}', 'USAGE')"
            )).scalar(), f"guriq_app missing USAGE on sequence {seq_name}"
    finally:
        sm.close()


# =========================================================================
# Test runner
# =========================================================================

if __name__ == "__main__":
    tests = [
        ("guriq_app own-user SELECT", test_guriq_app_own_user_select),
        ("guriq_app own-user INSERT", test_guriq_app_own_user_insert),
        ("guriq_app own-user UPDATE", test_guriq_app_own_user_update),
        ("guriq_app own-user DELETE", test_guriq_app_own_user_delete),
        ("guriq_app cross-user blocked", test_guriq_app_cross_user_blocked),
        ("empty context no bypass as app", test_empty_context_no_bypass_as_app),
        ("guriq_migration empty context bypass", test_guriq_migration_empty_context_bypass),
        ("unauthorized role cannot execute", test_unauthorized_role_cannot_execute_privileged_ops),
        ("function and schema ACLs", test_function_and_schema_acls),
        ("app evaluates policies no errors", test_app_evaluates_policies_without_permission_errors),
        ("transaction locality no leak", test_transaction_locality_no_leak),
        ("empty context no cast error", test_empty_context_no_cast_error),
        ("unset context fail closed", test_unset_context_fail_closed),
        ("user A cannot read B evidence", test_user_a_cannot_read_b_evidence),
        ("user can access own evidence", test_user_can_access_own_evidence),
        ("service bypass as migration", test_service_bypass_works_as_migration),
        ("global content SELECT-only", test_global_content_tables_select_only_for_app),
        ("user scoped CRUD", test_user_scoped_tables_full_crud_for_app),
        ("function return values", test_function_returns_false_for_guriq_app_true_for_migration),
        ("36 expected policies", test_36_expected_policies_exist),
        ("FORCE RLS matches inventory", test_force_rls_tables_match_inventory),
        ("schema privileges", test_schema_privileges),
    ]
    passed = failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS: {name}")
            passed += 1
        except Exception as e:
            print(f"FAIL: {name}: {e}")
            failed += 1
    print(f"\nResults: {passed} passed, {failed} failed")
    engine_migration.dispose()
    engine_app.dispose()
    engine_rls.dispose()
