"""Test that migration 0004 enables RLS on evidence table.

This test does not require a database connection; it only inspects the migration source.
"""
from pathlib import Path

def test_migration_0004_enables_rls_on_evidence():
    migration_path = Path(__file__).parent.parent.parent / "alembic" / "versions" / "0004_enable_rls_on_evidence.py"
    assert migration_path.exists(), f"Migration file not found at {migration_path}"

    content = migration_path.read_text()

    # Check that upgrade contains the expected ALTER TABLE
    assert "op.execute(\"ALTER TABLE evidence ENABLE ROW LEVEL SECURITY\")" in content, \
        "Upgrade does not contain expected ENABLE ROW LEVEL SECURITY statement"

    # Check that downgrade contains the expected ALTER TABLE (disable)
    assert "op.execute(\"ALTER TABLE evidence DISABLE ROW LEVEL SECURITY\")" in content, \
        "Downgrade does not contain expected DISABLE ROW LEVEL SECURITY statement"

    # Optionally, check revision identifiers
    assert "revision = '0004_enable_rls_on_evidence'" in content
    assert "down_revision = '589b_difficulty_provenance'" in content


if __name__ == "__main__":
    test_migration_0004_enables_rls_on_evidence()
    print("All tests passed.")