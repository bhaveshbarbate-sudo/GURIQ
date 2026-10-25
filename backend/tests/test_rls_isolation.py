"""RLS isolation tests against local PostgreSQL test database."""
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.database.context import set_user_context, get_user_context

# Only load .env if DATABASE_URL is not already set (e.g., by test runner)
if "DATABASE_URL" not in os.environ:
    load_dotenv()

# Use the test database URL but connect as non-superuser to enforce RLS
# The test container has user rls_test_a with no BYPASS RLS privilege
test_db_url = os.environ["DATABASE_URL"]
# Replace the user with rls_test_a (non-bypass user)
if "postgres:" in test_db_url:
    test_db_url = test_db_url.replace("postgres:", "rls_test_a:", 1)
    test_db_url = test_db_url.replace("postgresql://postgres:", "postgresql://rls_test_a:", 1)

engine = create_engine(test_db_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _reset_rls_context(session):
    """Reset RLS context for the current session.

    Uses RESET to clear the session variable completely, not just SET LOCAL to ''.
    """
    session.execute(text("RESET app.current_user_id"))
    session.commit()


def _ensure_test_users(sc, *user_ids):
    """Ensure test users exist via service bypass."""
    for uid in user_ids:
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid, "email": f"user{uid}@test.com", "pwd": "x"},
        )
    sc.commit()


def test_users_table_isolation():
    uid_a, uid_b = 1001, 2002
    sa = SessionLocal()
    set_user_context(sa, uid_a)
    sb = SessionLocal()
    set_user_context(sb, uid_b)
    sc = SessionLocal()
    set_user_context(sc, None)  # empty context = service bypass
    try:
        # Insert users via control session (service bypass)
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_a, "email": f"a@{uid_a}.test", "pwd": "x"},
        )
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_b, "email": f"b@{uid_b}.test", "pwd": "x"},
        )
        sc.commit()

        # Now set user contexts and test isolation
        ca = sa.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": uid_a}).scalar()
        cb = sb.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": uid_b}).scalar()
        cc = sc.execute(text("SELECT COUNT(*) FROM users")).scalar()
        assert ca == 1 and cb == 1 and cc >= 2, (
            f"users isolation failed: A={ca}, B={cb}, ctrl={cc}"
        )
        sa.execute(
            text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b}
        )
        sa.commit()
    finally:
        sa.close()
        sb.close()
        sc.close()


def test_profiles_table_isolation():
    uid_a, uid_b = 1002, 2003
    sa = SessionLocal()
    set_user_context(sa, uid_a)
    sb = SessionLocal()
    set_user_context(sb, uid_b)
    sc = SessionLocal()
    set_user_context(sc, None)  # empty context = service bypass
    try:
        # Insert users via control session
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_a, "email": f"a@{uid_a}.test", "pwd": "x"},
        )
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_b, "email": f"b@{uid_b}.test", "pwd": "x"},
        )
        sc.commit()

        sa.execute(
            text(
                "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) VALUES (:id, :uid, :name, :age, :skills, :interests, :goal) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": 1, "uid": uid_a, "name": "A", "age": 25, "skills": "", "interests": "", "goal": ""},
        )
        sb.execute(
            text(
                "INSERT INTO profiles (id, user_id, name, age, skills, interests, future_goal) VALUES (:id, :uid, :name, :age, :skills, :interests, :goal) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": 2, "uid": uid_b, "name": "B", "age": 30, "skills": "", "interests": "", "goal": ""},
        )
        sa.commit()
        sb.commit()
        pa = sa.execute(text("SELECT COUNT(*) FROM profiles WHERE user_id = :uid"), {"uid": uid_a}).scalar()
        pb = sb.execute(text("SELECT COUNT(*) FROM profiles WHERE user_id = :uid"), {"uid": uid_b}).scalar()
        pc = sc.execute(text("SELECT COUNT(*) FROM profiles")).scalar()
        assert pa == 1 and pb == 1 and pc >= 2, (
            f"profiles isolation failed: A={pa}, B={pb}, ctrl={pc}"
        )
        sa.execute(text("DELETE FROM profiles WHERE id IN (1, 2)"))
        sa.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
        sa.commit()
    finally:
        sa.close()
        sb.close()
        sc.close()


def test_missions_table_isolation():
    uid_a, uid_b = 1003, 2004
    sa = SessionLocal()
    set_user_context(sa, uid_a)
    sb = SessionLocal()
    set_user_context(sb, uid_b)
    sc = SessionLocal()
    set_user_context(sc, None)  # empty context = service bypass
    try:
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_a, "email": f"a@{uid_a}.test", "pwd": "x"},
        )
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_b, "email": f"b@{uid_b}.test", "pwd": "x"},
        )
        sc.commit()

        sa.execute(
            text(
                "INSERT INTO missions (id, user_id, title, description, rationale, mission_type, difficulty, mission_date, metadata_json, is_completed, created_at, updated_at) VALUES (:id, :uid, :title, :desc, :rationale, :mtype, :diff, NOW(), '{}', false, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": 1, "uid": uid_a, "title": "Mission A", "desc": "", "rationale": "", "mtype": "learn", "diff": "beginner"},
        )
        sb.execute(
            text(
                "INSERT INTO missions (id, user_id, title, description, rationale, mission_type, difficulty, mission_date, metadata_json, is_completed, created_at, updated_at) VALUES (:id, :uid, :title, :desc, :rationale, :mtype, :diff, NOW(), '{}', false, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": 2, "uid": uid_b, "title": "Mission B", "desc": "", "rationale": "", "mtype": "learn", "diff": "beginner"},
        )
        sa.commit()
        sb.commit()
        ma = sa.execute(text("SELECT COUNT(*) FROM missions WHERE user_id = :uid"), {"uid": uid_a}).scalar()
        mb = sb.execute(text("SELECT COUNT(*) FROM missions WHERE user_id = :uid"), {"uid": uid_b}).scalar()
        mc = sc.execute(text("SELECT COUNT(*) FROM missions")).scalar()
        assert ma == 1 and mb == 1 and mc >= 2, (
            f"missions isolation failed: A={ma}, B={mb}, ctrl={mc}"
        )
        sa.execute(text("DELETE FROM missions WHERE id IN (1, 2)"))
        sa.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
        sa.commit()
    finally:
        sa.close()
        sb.close()
        sc.close()


def test_evidence_table_isolation():
    uid_a, uid_b = 1004, 2005
    sa = SessionLocal()
    set_user_context(sa, uid_a)
    sb = SessionLocal()
    set_user_context(sb, uid_b)
    sc = SessionLocal()
    set_user_context(sc, None)  # empty context = service bypass
    try:
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_a, "email": f"a@{uid_a}.test", "pwd": "x"},
        )
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_b, "email": f"b@{uid_b}.test", "pwd": "x"},
        )
        sc.commit()

        eid = sc.execute(
            text(
                "INSERT INTO exercise_identity (id, canonical_key, slug, exercise_type, created_at) VALUES (gen_random_uuid(), 'extest', 'extest', 'multiple_choice', NOW()) ON CONFLICT (canonical_key) DO NOTHING RETURNING id"
            )
        ).fetchone()
        if eid is None:
            eid = sc.execute(text("SELECT id FROM exercise_identity WHERE canonical_key = 'extest'")).fetchone()[0]
        else:
            eid = eid[0]
        vid = sc.execute(
            text(
                "INSERT INTO exercise_version (id, exercise_identity_id, version_number, canonical_hash, content_json, solution_data, skill_version_refs, dependency_hashes, created_at, difficulty, difficulty_explicitly_set) VALUES (gen_random_uuid(), :eid, 1, 'hash', '{}', '{}', '[]', '{}', NOW(), 'beginner', false) RETURNING id"
            ),
            {"eid": eid},
        ).fetchone()[0]
        sc.commit()

        sa.execute(
            text(
                "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), :uid, :eid, :vid, :sub, :eval, NOW())"
            ),
            {"uid": uid_a, "eid": eid, "vid": vid, "sub": "{}", "eval": "{}"},
        )
        sb.execute(
            text(
                "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), :uid, :eid, :vid, :sub, :eval, NOW())"
            ),
            {"uid": uid_b, "eid": eid, "vid": vid, "sub": "{}", "eval": "{}"},
        )
        sa.commit()
        sb.commit()
        ea = sa.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"), {"uid": uid_a}).scalar()
        eb = sb.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"), {"uid": uid_b}).scalar()
        ec = sc.execute(text("SELECT COUNT(*) FROM evidence")).scalar()
        assert ea == 1 and eb == 1 and ec >= 2, (
            f"evidence isolation failed: A={ea}, B={eb}, ctrl={ec}"
        )
        sa.execute(text("DELETE FROM evidence WHERE user_id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
        sc.execute(text("DELETE FROM exercise_version WHERE id = :vid"), {"vid": vid})
        sc.execute(text("DELETE FROM exercise_identity WHERE id = :eid"), {"eid": eid})
        sa.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
        sa.commit()
        sc.commit()
    finally:
        sa.close()
        sb.close()
        sc.close()


def test_transaction_locality_no_leak():
    """Context set in one transaction must not leak into a later transaction."""
    uid = 1005
    s = SessionLocal()
    try:
        set_user_context(s, uid)
        s.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid, "email": f"l{uid}@test.com", "pwd": "x"},
        )
        s.commit()
        # After commit, SET LOCAL scope ends; context must be cleared
        ctx = get_user_context(s)
        assert ctx is None, f"Context leaked across commit: {ctx}"
        # Explicitly reset to NULL to ensure fail-closed behavior
        _reset_rls_context(s)
        cnt = s.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": uid}).scalar()
        # After commit and reset, context is cleared (fail-closed), so should see 0
        assert cnt == 0, f"Query after commit saw rows despite no context: {cnt}"
        # Cleanup
        s.execute(text("DELETE FROM users WHERE id = :id"), {"id": uid})
        s.commit()
    finally:
        _reset_rls_context(s)
        s.close()


def test_empty_context_no_cast_error():
    """Test that empty-string context does not cause integer cast error on evidence."""
    s = SessionLocal()
    try:
        # Set empty context like set_user_context(session, None) does
        set_user_context(s, None)
        # This should NOT throw "invalid input syntax for type integer"
        cnt = s.execute(text("SELECT COUNT(*) FROM evidence")).scalar()
        assert cnt >= 0, f"Empty context should not cause cast error; got {cnt}"
    finally:
        _reset_rls_context(s)
        s.close()


def test_unset_context_fail_closed():
    """Test that completely unset context (no SET LOCAL) also fails closed."""
    s = SessionLocal()
    try:
        # No SET LOCAL at all - current_setting returns NULL
        cnt = s.execute(text("SELECT COUNT(*) FROM evidence")).scalar()
        assert cnt == 0, f"Unset context should see 0 rows (fail-closed); got {cnt}"
    finally:
        _reset_rls_context(s)
        s.close()


def test_user_a_cannot_read_b_evidence():
    """Test that user A cannot read user B's evidence rows."""
    uid_a, uid_b = 1007, 2008
    sa = SessionLocal()
    set_user_context(sa, uid_a)
    sb = SessionLocal()
    set_user_context(sb, uid_b)
    sc = SessionLocal()
    set_user_context(sc, None)  # empty context = service bypass
    try:
        # Insert test users via control session
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_a, "email": f"a@{uid_a}.test", "pwd": "x"},
        )
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid_b, "email": f"b@{uid_b}.test", "pwd": "x"},
        )
        sc.commit()

        # Create exercise data via control session (no RLS)
        eid = sc.execute(
            text(
                "INSERT INTO exercise_identity (id, canonical_key, slug, exercise_type, created_at) VALUES (gen_random_uuid(), 'extest2', 'extest2', 'multiple_choice', NOW()) RETURNING id"
            )
        ).fetchone()[0]
        vid = sc.execute(
            text(
                "INSERT INTO exercise_version (id, exercise_identity_id, version_number, canonical_hash, content_json, solution_data, skill_version_refs, dependency_hashes, created_at, difficulty, difficulty_explicitly_set) VALUES (gen_random_uuid(), :eid, 1, 'hash', '{}', '{}', '[]', '{}', NOW(), 'beginner', false) RETURNING id"
            ),
            {"eid": eid},
        ).fetchone()[0]
        sc.commit()

        # User A inserts their evidence
        sa.execute(
            text(
                "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), :uid, :eid, :vid, '{}', '{}', NOW())"
            ),
            {"uid": uid_a, "eid": eid, "vid": vid},
        )
        sa.commit()

        # User B inserts their evidence
        sb.execute(
            text(
                "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), :uid, :eid, :vid, '{}', '{}', NOW())"
            ),
            {"uid": uid_b, "eid": eid, "vid": vid},
        )
        sb.commit()

        # A should see only their row
        cnt_a = sa.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"), {"uid": uid_a}).scalar()
        assert cnt_a == 1, f"A should see 1 row, got {cnt_a}"

        # B should see only their row
        cnt_b = sb.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"), {"uid": uid_b}).scalar()
        assert cnt_b == 1, f"B should see 1 row, got {cnt_b}"

        # Control (service bypass) should see all rows
        cnt_c = sc.execute(text("SELECT COUNT(*) FROM evidence")).scalar()
        assert cnt_c >= 2, f"Control (service bypass) should see all rows, got {cnt_c}"

        # Cross-read test: A queries for B's user_id explicitly
        b_rows_for_a = sa.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"), {"uid": uid_b}).scalar()
        assert b_rows_for_a == 0, f"A should not see B's rows via explicit query, got {b_rows_for_a}"

    finally:
        # Cleanup
        sa.execute(text("DELETE FROM evidence WHERE user_id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
        sa.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
        sa.commit()
        sc.execute(text("DELETE FROM exercise_version WHERE id = :vid"), {"vid": vid})
        sc.execute(text("DELETE FROM exercise_identity WHERE id = :eid"), {"eid": eid})
        sc.commit()
        _reset_rls_context(sa)
        _reset_rls_context(sb)
        _reset_rls_context(sc)
        sa.close()
        sb.close()
        sc.close()


def test_user_can_access_own_evidence():
    """Test that a user can read and write their own evidence."""
    uid = 1009
    sa = SessionLocal()
    set_user_context(sa, uid)
    sc = SessionLocal()
    set_user_context(sc, None)  # empty context = service bypass
    try:
        # Insert test user via control session
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": uid, "email": f"own@{uid}.test", "pwd": "x"},
        )
        sc.commit()

        # Create exercise data
        eid = sc.execute(
            text(
                "INSERT INTO exercise_identity (id, canonical_key, slug, exercise_type, created_at) VALUES (gen_random_uuid(), 'extest3', 'extest3', 'multiple_choice', NOW()) RETURNING id"
            )
        ).fetchone()[0]
        vid = sc.execute(
            text(
                "INSERT INTO exercise_version (id, exercise_identity_id, version_number, canonical_hash, content_json, solution_data, skill_version_refs, dependency_hashes, created_at, difficulty, difficulty_explicitly_set) VALUES (gen_random_uuid(), :eid, 1, 'hash', '{}', '{}', '[]', '{}', NOW(), 'beginner', false) RETURNING id"
            ),
            {"eid": eid},
        ).fetchone()[0]
        sc.commit()

        # User inserts their evidence
        sa.execute(
            text(
                "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), :uid, :eid, :vid, '{}', '{}', NOW()) RETURNING id"
            ),
            {"uid": uid, "eid": eid, "vid": vid},
        )
        sa.commit()

        # User reads their evidence
        cnt = sa.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = :uid"), {"uid": uid}).scalar()
        assert cnt == 1, f"User should see their own row, got {cnt}"

        # User reads specific evidence
        row = sa.execute(text("SELECT user_id FROM evidence WHERE user_id = :uid"), {"uid": uid}).fetchone()
        assert row[0] == uid, f"Row should belong to user {uid}, got {row[0]}"

    finally:
        sa.execute(text("DELETE FROM evidence WHERE user_id = :uid"), {"uid": uid})
        sa.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": uid})
        sa.commit()
        sc.execute(text("DELETE FROM exercise_version WHERE id = :vid"), {"vid": vid})
        sc.execute(text("DELETE FROM exercise_identity WHERE id = :eid"), {"eid": eid})
        sc.commit()
        _reset_rls_context(sa)
        _reset_rls_context(sc)
        sa.close()
        sc.close()


def test_service_bypass_works():
    """Test that service-bypass policy allows operations when context is empty string."""
    sc = SessionLocal()
    set_user_context(sc, None)  # empty context = service bypass
    try:
        # Create test user
        sc.execute(
            text(
                "INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (1010, 'svc@test.com', 'x', NOW(), NOW()) ON CONFLICT DO NOTHING"
            )
        )
        sc.commit()

        # Create exercise data
        row = sc.execute(
            text(
                "INSERT INTO exercise_identity (id, canonical_key, slug, exercise_type, created_at) VALUES (gen_random_uuid(), 'extest4', 'extest4', 'multiple_choice', NOW()) ON CONFLICT (canonical_key) DO NOTHING RETURNING id"
            )
        ).fetchone()
        if row:
            eid = row[0]
        else:
            eid = sc.execute(text("SELECT id FROM exercise_identity WHERE canonical_key = 'extest4'")).fetchone()[0]

        row = sc.execute(
            text(
                "INSERT INTO exercise_version (id, exercise_identity_id, version_number, canonical_hash, content_json, solution_data, skill_version_refs, dependency_hashes, created_at, difficulty, difficulty_explicitly_set) VALUES (gen_random_uuid(), :eid, 1, 'hash', '{}', '{}', '[]', '{}', NOW(), 'beginner', false) ON CONFLICT DO NOTHING RETURNING id"
            ),
            {"eid": eid},
        ).fetchone()
        if row:
            vid = row[0]
        else:
            vid = sc.execute(text("SELECT id FROM exercise_version WHERE exercise_identity_id = :eid AND version_number = 1"), {"eid": eid}).fetchone()[0]

        sc.commit()

        # Service context: empty string (like set_user_context(session, None))
        set_user_context(sc, None)

        # Service insert should succeed via service-bypass policy
        sc.execute(
            text(
                "INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), 1010, :eid, :vid, '{}', '{}', NOW()) RETURNING id"
            ),
            {"eid": eid, "vid": vid},
        )
        sc.commit()

        # Verify row exists
        cnt = sc.execute(text("SELECT COUNT(*) FROM evidence WHERE user_id = 1010")).scalar()
        assert cnt == 1, f"Service bypass should allow insert, got {cnt}"

    finally:
        sc.execute(text("DELETE FROM evidence WHERE user_id = 1010"))
        sc.execute(text("DELETE FROM exercise_version WHERE id = :vid"), {"vid": vid})
        sc.execute(text("DELETE FROM exercise_identity WHERE id = :eid"), {"eid": eid})
        sc.execute(text("DELETE FROM users WHERE id = 1010"))
        sc.commit()
        _reset_rls_context(sc)
        sc.close()


if __name__ == "__main__":
    tests = [
        ("users table isolation", test_users_table_isolation),
        ("profiles table isolation", test_profiles_table_isolation),
        ("missions table isolation", test_missions_table_isolation),
        ("evidence table isolation", test_evidence_table_isolation),
        ("transaction locality no leak", test_transaction_locality_no_leak),
        ("empty context no cast error", test_empty_context_no_cast_error),
        ("unset context fail closed", test_unset_context_fail_closed),
        ("user A cannot read B evidence", test_user_a_cannot_read_b_evidence),
        ("user can access own evidence", test_user_can_access_own_evidence),
        ("service bypass works", test_service_bypass_works),
    ]
    passed = 0
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS: {name}")
            passed += 1
        except Exception as e:
            print(f"FAIL: {name}: {e}")
            failed += 1
    print(f"\nResults: {passed} passed, {failed} failed")
    engine.dispose()
