import os
import sys
sys.path.insert(0, r"C:\Users\bhave\GURIQ\backend")
os.environ["DATABASE_URL"] = "postgresql://rls_test_a:testpass123@localhost:5433/guriq_rls_test"

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.database.context import set_user_context, get_user_context

engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def _reset_rls_context(session):
    try:
        session.rollback()
    except Exception:
        pass
    session.execute(text("SET app.current_user_id = '999999999'"))
    session.commit()

# Simulate test_evidence_table_isolation
print("=== Simulating test_evidence_table_isolation ===")
uid_a, uid_b = 1004, 2005
sa = SessionLocal()
set_user_context(sa, uid_a)
sb = SessionLocal()
set_user_context(sb, uid_b)
sc = SessionLocal()
set_user_context(sc, None)

# Insert users
sc.execute(text("INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"), {"id": uid_a, "email": f"a@{uid_a}.test", "pwd": "x"})
sc.execute(text("INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"), {"id": uid_b, "email": f"b@{uid_b}.test", "pwd": "x"})
sc.commit()
set_user_context(sc, None)

# Create exercise data
eid = sc.execute(text("INSERT INTO exercise_identity (id, canonical_key, slug, exercise_type, created_at) VALUES (gen_random_uuid(), :ck, :slug, 'multiple_choice', NOW()) ON CONFLICT (canonical_key) DO NOTHING RETURNING id"), {"ck": f"rls_evidence_{uid_a}_{uid_b}", "slug": f"rls_evidence_{uid_a}_{uid_b}"}).fetchone()
if eid is None:
    eid = sc.execute(text("SELECT id FROM exercise_identity WHERE canonical_key = :ck"), {"ck": f"rls_evidence_{uid_a}_{uid_b}"}).fetchone()[0]
else:
    eid = eid[0]
vid_row = sc.execute(text("INSERT INTO exercise_version (id, exercise_identity_id, version_number, canonical_hash, content_json, solution_data, skill_version_refs, dependency_hashes, created_at, difficulty, difficulty_explicitly_set) VALUES (gen_random_uuid(), :eid, 1, 'hash', '{}', '{}', '[]', '{}', NOW(), 'beginner', false) ON CONFLICT DO NOTHING RETURNING id"), {"eid": eid}).fetchone()
if vid_row is None:
    vid = sc.execute(text("SELECT id FROM exercise_version WHERE exercise_identity_id = :eid AND version_number = 1"), {"eid": eid}).fetchone()[0]
else:
    vid = vid_row[0]
sc.commit()
set_user_context(sc, None)

# Insert evidence
sa.execute(text("INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), :uid, :eid, :vid, '{}', '{}', NOW()) ON CONFLICT (user_id, exercise_version_id) DO NOTHING"), {"uid": uid_a, "eid": eid, "vid": vid})
sa.commit()
set_user_context(sa, uid_a)
sb.execute(text("INSERT INTO evidence (id, user_id, exercise_identity_id, exercise_version_id, submission_data, evaluation_result, created_at) VALUES (gen_random_uuid(), :uid, :eid, :vid, '{}', '{}', NOW()) ON CONFLICT (user_id, exercise_version_id) DO NOTHING"), {"uid": uid_b, "eid": eid, "vid": vid})
sb.commit()
set_user_context(sb, uid_b)

# Cleanup
set_user_context(sc, None)
sc.execute(text("DELETE FROM evidence WHERE user_id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
sc.commit()
set_user_context(sc, None)
sc.execute(text("DELETE FROM exercise_version WHERE id = :vid"), {"vid": vid})
sc.commit()
set_user_context(sc, None)
sc.execute(text("DELETE FROM exercise_identity WHERE canonical_key = :ck"), {"ck": f"rls_evidence_{uid_a}_{uid_b}"})
sc.commit()
set_user_context(sc, None)
sc.execute(text("DELETE FROM users WHERE id IN (:a, :b)"), {"a": uid_a, "b": uid_b})
sc.commit()
print("Evidence test complete")

# Now simulate test_transaction_locality_no_leak
print("\n=== Simulating test_transaction_locality_no_leak ===")
uid = 1005
s = SessionLocal()
try:
    try:
        s.rollback()
        print(f"After rollback: in_tx={s.in_transaction()}")
    except Exception as e:
        print(f"Rollback failed: {e}")
    
    val = s.execute(text("SELECT current_setting('app.current_user_id', true)")).scalar()
    print(f"current_setting after rollback: '{val}'")
    
    # Clean slate
    s.execute(text("DELETE FROM users WHERE id = :id"), {"id": uid})
    s.commit()
    
    set_user_context(s, uid)
    s.execute(text("INSERT INTO users (id, email, password_hash, created_at, updated_at) VALUES (:id, :email, :pwd, NOW(), NOW()) ON CONFLICT (id) DO NOTHING"), {"id": uid, "email": f"l{uid}@test.com", "pwd": "x"})
    s.commit()
    
    ctx = get_user_context(s)
    print(f"ctx after commit: {ctx}")
    
    _reset_rls_context(s)
    print(f"After _reset_rls_context: ctx={get_user_context(s)}")
    
    val2 = s.execute(text("SELECT current_setting('app.current_user_id', true)")).scalar()
    print(f"current_setting after reset: '{val2}'")
    
    cnt = s.execute(text("SELECT COUNT(*) FROM users WHERE id = :uid"), {"uid": uid}).scalar()
    print(f"count: {cnt}")
    
    s.execute(text("DELETE FROM users WHERE id = :id"), {"id": uid})
    s.commit()
    
    print("PASS" if cnt == 0 else f"FAIL: count={cnt}")
finally:
    _reset_rls_context(s)
    s.close()
    engine.dispose()
