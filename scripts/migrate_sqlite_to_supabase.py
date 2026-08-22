"""
SQLite → Supabase PostgreSQL Data Migration Utility
====================================================

Controlled, production-safe migration of development data from the local
SQLite database (backend/guriq.db) to the configured Supabase PostgreSQL
instance.

USAGE
-----
    python scripts/migrate_sqlite_to_supabase.py --dry-run   # Validate only
    python scripts/migrate_sqlite_to_supabase.py --apply     # Perform migration

SAFETY GUARANTEES
-----------------
1. Default mode is DRY-RUN. Writes only occur with --apply.
2. Refuses to run if DATABASE_URL is missing or points to SQLite.
3. Refuses to run if any expected table is missing in source or target.
4. Preserves primary-key values exactly.
5. Detects duplicate target PKs; compares rows; stops on conflict.
6. One overall transaction. Rolls back on any failure.
7. Resets PostgreSQL sequences after successful insert.
8. Never modifies the SQLite source.
9. Never executes DROP / TRUNCATE / DELETE on the target.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Ensure backend is on sys.path so we can import app.database.base
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.postgresql import JSONB
from psycopg2.extras import Json as Psycopg2Json

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Migration order respects FK dependencies: parents before children.
# Derived from the actual SQLAlchemy model FK definitions.
MIGRATION_ORDER: List[str] = [
    # Tier 1: No incoming FKs
    "users",
    # Tier 2: Depend on users
    "profiles",
    "user_stats",
    "onboarding_states",
    # Tier 3: Depend on users, roadmaps
    "roadmaps",
    # Tier 4: Depend on roadmaps
    "roadmap_phases",
    # Tier 5: Depend on users
    "conversations",
    # Tier 6: Depend on conversations
    "messages",
    # Tier 7: Depend on users + roadmaps
    "missions",
    # Tier 8: Depend on users + missions
    "mission_attempts",
    # Tier 9: Depend on users + missions + mission_attempts
    "ai_evaluations",
    # Tier 10: Depend on users + missions + mission_attempts
    "reflections",
]

# Tables that have integer auto-increment PKs requiring sequence reset.
SEQUENCE_RESET_TABLES: List[str] = MIGRATION_ORDER

# JSON/JSONB columns per table (SQLite stores as TEXT; Supabase as JSONB).
JSONB_COLUMNS: Dict[str, List[str]] = {
    "ai_evaluations": ["raw_ai_output", "validated_output"],
    "mission_attempts": ["metadata_json"],
    "missions": ["metadata_json"],
    "reflections": ["metadata_json"],
    "roadmaps": ["phases_data"],
}


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class TablePlan:
    """Migration plan for a single table."""

    name: str
    source_count: int
    target_count_before: int
    rows_to_insert: int = 0
    rows_skipped_identical: int = 0
    rows_conflicting: int = 0
    conflicts: List[Dict[str, Any]] = field(default_factory=list)
    sample_source: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class MigrationReport:
    """Complete migration report."""

    dry_run: bool
    started_at: str
    finished_at: Optional[str] = None
    source_path: str = ""
    target_db: str = ""
    tables_planned: List[TablePlan] = field(default_factory=list)
    inserted_rows: int = 0
    skipped_rows: int = 0
    conflict_rows: int = 0
    sequences_reset: List[str] = field(default_factory=list)
    post_row_counts: Dict[str, Tuple[int, int]] = field(default_factory=dict)  # (source, target)
    jsonb_validated: Dict[str, int] = field(default_factory=dict)
    fk_violations: List[str] = field(default_factory=list)
    unexpected_target_rows: List[str] = field(default_factory=list)
    success: bool = False
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def load_database_url() -> str:
    """Load DATABASE_URL from backend/.env."""
    env_path = BACKEND_DIR / ".env"
    if not env_path.exists():
        raise FileNotFoundError(f".env not found at {env_path}")
    load_dotenv(env_path)
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL not set in backend/.env")
    if "sqlite" in url.lower():
        raise RuntimeError(
            "DATABASE_URL points to SQLite. Refusing to migrate to SQLite."
        )
    return url


def get_source_path() -> Path:
    """Resolve the actual SQLite database path used by the application."""
    # The application reads DATABASE_URL from config.py; default is sqlite:///./guriq.db
    # When running from backend/, this resolves to backend/guriq.db.
    candidate = BACKEND_DIR / "guriq.db"
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"SQLite database not found at {candidate}")


def normalize_json(value: Any) -> Any:
    """SQLite stores JSON as TEXT. Parse it; if it's a string, try JSON-decoding."""
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, ValueError):
            return value
    return value


# Boolean columns per table (SQLite stores as 0/1; PostgreSQL needs true/false)
BOOLEAN_COLUMNS: Dict[str, List[str]] = {
    "roadmaps": ["is_active"],
    "missions": ["is_completed"],
    "user_stats": [],  # no booleans
    "users": [],  # no booleans
    "profiles": [],
    "onboarding_states": [],
    "conversations": [],
    "messages": [],
    "mission_attempts": [],
    "ai_evaluations": [],
    "reflections": [],
    "roadmap_phases": [],
}

# PostgreSQL reserved keywords that need quoting in INSERT statements
RESERVED_COLUMNS: Dict[str, List[str]] = {
    "roadmap_phases": ["order"],
    # Add any other tables with reserved column names here
}


def quote_column(col: str, table: str) -> str:
    """Quote column if it's a reserved keyword in PostgreSQL."""
    if table in RESERVED_COLUMNS and col in RESERVED_COLUMNS[table]:
        return f'"{col}"'
    return col


def serialize_json_for_pg(value: Any) -> Any:
    """Ensure a value is a Python dict/list so SQLAlchemy serializes it as JSONB.
    Wrap with Psycopg2Json to ensure proper JSONB serialization."""
    if value is None:
        return None
    parsed = normalize_json(value)
    if isinstance(parsed, (dict, list)):
        return Psycopg2Json(parsed)
    # Fall back to wrapping non-JSON content
    return Psycopg2Json({"_raw": str(parsed)})


def coerce_booleans(row: Dict[str, Any], table: str) -> Dict[str, Any]:
    """Convert integer 0/1 to Python bool for known boolean columns."""
    out = dict(row)
    for col in BOOLEAN_COLUMNS.get(table, []):
        if col in out and out[col] is not None:
            out[col] = bool(out[col])
    return out


def fetch_table_columns(insp, table: str) -> List[str]:
    """Return the column names for a table."""
    return [c["name"] for c in insp.get_columns(table)]


def fetch_pk_column(insp, table: str) -> str:
    """Return the primary key column name for a table."""
    pk = insp.get_pk_constraint(table)
    cols = pk.get("constrained_columns") or []
    if not cols:
        raise RuntimeError(f"Table '{table}' has no primary key")
    return cols[0]


def has_sequence_for_table(engine, schema: str, table: str, pk_col: str) -> bool:
    """Check whether PostgreSQL has an auto-increment sequence for the given column."""
    sql = text(
        """
        SELECT pg_get_serial_sequence(:tname, :cname) AS seq
    """
    )
    row = engine.connect().execute(sql, {"tname": f"{schema}.{table}", "cname": pk_col}).fetchone()
    return bool(row and row[0])


def reset_sequence(engine, schema: str, table: str, pk_col: str) -> Optional[str]:
    """Reset the PostgreSQL sequence to MAX(pk_col). Returns the sequence name."""
    with engine.connect() as conn:
        seq_name = conn.execute(
            text("SELECT pg_get_serial_sequence(:tname, :cname)"),
            {"tname": f"{schema}.{table}", "cname": pk_col},
        ).scalar()
        if not seq_name:
            return None
        conn.execute(
            text(f"SELECT setval(:seq, COALESCE((SELECT MAX({pk_col}) FROM {schema}.{table}), 1), true)"),
            {"seq": seq_name},
        )
        conn.commit()
    return seq_name


# Module-level context for log safety (set during migration)
_current_table: Optional[str] = None


def normalize_json_for_comparison(value: Any) -> Any:
    """Normalize JSON value for comparison: parse strings, normalize dicts."""
    parsed = normalize_json(value)
    if isinstance(parsed, dict):
        return {k: normalize_json_for_comparison(v) for k, v in parsed.items()}
    if isinstance(parsed, list):
        return [normalize_json_for_comparison(v) for v in parsed]
    return parsed


def serialize_row_for_log(row: Dict[str, Any]) -> Dict[str, Any]:
    """Return a log-safe representation of a row (no passwords, no JSON dumps)."""
    safe = {}
    table = _current_table
    for k, v in row.items():
        if k in ("password_hash",):
            safe[k] = "<redacted>"
        elif table and k in JSONB_COLUMNS.get(table, []):
            safe[k] = f"<jsonb:{type(v).__name__}>"
        else:
            safe[k] = v
    return safe


# ---------------------------------------------------------------------------
# Core migration logic
# ---------------------------------------------------------------------------


def validate_schemas(source_engine, target_engine) -> None:
    """Verify both source and target have the expected tables."""
    src_insp = inspect(source_engine)
    tgt_insp = inspect(target_engine)

    src_tables = set(src_insp.get_table_names())
    tgt_tables = set(tgt_insp.get_table_names())

    missing_in_source = [t for t in MIGRATION_ORDER if t not in src_tables]
    if missing_in_source:
        raise RuntimeError(f"Source SQLite is missing tables: {missing_in_source}")

    missing_in_target = [t for t in MIGRATION_ORDER if t not in tgt_tables]
    if missing_in_target:
        raise RuntimeError(f"Target Supabase is missing tables: {missing_in_target}")

    # Verify column parity per table
    for table in MIGRATION_ORDER:
        src_cols = set(fetch_table_columns(src_insp, table))
        tgt_cols = set(fetch_table_columns(tgt_insp, table))
        src_only = src_cols - tgt_cols
        tgt_only = tgt_cols - src_cols
        if src_only:
            print(f"  WARNING: '{table}' has source-only columns: {src_only}")
        if tgt_only:
            print(f"  WARNING: '{table}' has target-only columns: {tgt_only}")


def fetch_source_rows(source_engine, table: str) -> List[Dict[str, Any]]:
    """Fetch all rows from a SQLite table as a list of dicts."""
    with source_engine.connect() as conn:
        result = conn.execute(text(f"SELECT * FROM {table}"))
        return [dict(row._mapping) for row in result]


def fetch_target_pks(target_engine, table: str, pk_col: str) -> Dict[Any, Dict[str, Any]]:
    """Fetch target rows keyed by PK."""
    with target_engine.connect() as conn:
        result = conn.execute(text(f"SELECT * FROM {table}"))
        out: Dict[Any, Dict[str, Any]] = {}
        for row in result:
            d = dict(row._mapping)
            out[d[pk_col]] = d
        return out


def compare_rows(src: Dict[str, Any], tgt: Dict[str, Any], table: str) -> bool:
    """Compare two rows for equality. JSON columns are compared as parsed structures.
    Datetime/date/boolean values are normalized for cross-backend compatibility."""
    from datetime import datetime, date

    def normalize_value(v: Any) -> Any:
        """Normalize a value for comparison: datetime/date -> ISO string, bool -> int."""
        if isinstance(v, datetime):
            return v.strftime("%Y-%m-%d %H:%M:%S.%f")
        if isinstance(v, date):
            return v.strftime("%Y-%m-%d")
        if isinstance(v, bool):
            return int(v)
        return v

    # Compare every key present in source
    for k, sv in src.items():
        if k in JSONB_COLUMNS.get(table, []):
            sv_norm = normalize_json_for_comparison(sv)
            tv_norm = normalize_json_for_comparison(tgt.get(k))
            if sv_norm != tv_norm:
                return False
        else:
            tv = tgt.get(k)
            sv_n = normalize_value(sv)
            tv_n = normalize_value(tv)
            if sv_n != tv_n:
                return False
    return True


def migrate(dry_run: bool = True) -> MigrationReport:
    """Execute the migration plan."""
    db_url = load_database_url()
    src_path = get_source_path()

    # Source: SQLite via raw sqlite3 path URL (SQLAlchemy supports it)
    src_url = f"sqlite:///{src_path}"
    source_engine = create_engine(src_url, future=True)
    target_engine = create_engine(db_url, future=True)

    report = MigrationReport(
        dry_run=dry_run,
        started_at=datetime.utcnow().isoformat() + "Z",
        source_path=str(src_path),
        target_db="supabase_postgres",
    )

    print("=" * 70)
    print("SQLite → Supabase Data Migration Utility")
    print("=" * 70)
    print(f"Mode: {'DRY-RUN' if dry_run else 'APPLY'}")
    print(f"Source: {report.source_path}")
    print(f"Target: Supabase PostgreSQL")
    print()

    # Phase 1: schema validation
    print("[1/5] Validating source and target schemas...")
    validate_schemas(source_engine, target_engine)
    print("  Schema validation passed.")
    print()

    src_insp = inspect(source_engine)
    tgt_insp = inspect(target_engine)

    # Phase 2: plan each table
    print("[2/5] Building migration plan...")
    plans: List[TablePlan] = []
    for table in MIGRATION_ORDER:
        pk_col = fetch_pk_column(src_insp, table)
        _current_table = table
        src_rows = fetch_source_rows(source_engine, table)
        tgt_rows = fetch_target_pks(target_engine, table, pk_col)

        plan = TablePlan(
            name=table,
            source_count=len(src_rows),
            target_count_before=len(tgt_rows),
            sample_source=[serialize_row_for_log(r) for r in src_rows[:2]],
        )

        # Classify each source row
        for src in src_rows:
            pk_val = src[pk_col]
            if pk_val in tgt_rows:
                if compare_rows(src, tgt_rows[pk_val], table):
                    plan.rows_skipped_identical += 1
                else:
                    plan.rows_conflicting += 1
                    plan.conflicts.append({
                        "pk": pk_val,
                        "source": serialize_row_for_log(src),
                        "target": serialize_row_for_log(tgt_rows[pk_val]),
                    })
            else:
                plan.rows_to_insert += 1

        plans.append(plan)
        print(
            f"  {table}: src={plan.source_count} "
            f"target_before={plan.target_count_before} "
            f"to_insert={plan.rows_to_insert} "
            f"identical={plan.rows_skipped_identical} "
            f"conflicts={plan.rows_conflicting}"
        )
    print()

    # Conflict gate
    total_conflicts = sum(p.rows_conflicting for p in plans)
    if total_conflicts > 0:
        print(f"ABORT: {total_conflicts} conflicting primary key(s) detected.")
        for p in plans:
            for c in p.conflicts:
                print(f"  Table: {p.name}, PK={c['pk']}")
                print(f"    source: {c['source']}")
                print(f"    target: {c['target']}")
        report.error = f"{total_conflicts} PK conflict(s); aborting."
        report.tables_planned = plans
        report.conflict_rows = total_conflicts
        return report

    # Phase 3: dry-run report
    total_to_insert = sum(p.rows_to_insert for p in plans)
    total_skipped = sum(p.rows_skipped_identical for p in plans)
    report.inserted_rows = total_to_insert
    report.skipped_rows = total_skipped
    report.tables_planned = plans

    if report.dry_run:
        print(f"[3/5] DRY-RUN summary:")
        print(f"  Rows to insert: {total_to_insert}")
        print(f"  Rows already identical (skipped): {total_skipped}")
        print(f"  Rows conflicting: 0")
        print()
        print("No writes performed. Use --apply to execute.")
        return report

    # Phase 4: apply migration
    print("[3/5] Applying migration (one transaction)...")
    try:
        with target_engine.begin() as conn:
            for plan in plans:
                pk_col = fetch_pk_column(src_insp, plan.name)
                _current_table = plan.name

                # Skip tables where all rows already exist and are identical
                if plan.rows_to_insert == 0:
                    print(f"  SKIP {plan.name} (already {plan.target_count_before} identical rows)")
                    continue

                # Fetch only the rows that need insertion (those not in target, or new)
                src_rows_all = fetch_source_rows(source_engine, plan.name)
                tgt_pks = set(fetch_target_pks(
                    target_engine, plan.name, pk_col
                ).keys())

                # Build list of rows to insert = those whose PK is not in target
                json_cols = JSONB_COLUMNS.get(plan.name, [])
                rows_to_insert: List[Dict[str, Any]] = []
                for r in src_rows_all:
                    if r[pk_col] in tgt_pks:
                        # Already exists; only insert if NOT identical (shouldn't happen post-conflict-gate)
                        tgt_row = fetch_target_pks(target_engine, plan.name, pk_col).get(r[pk_col])
                        if tgt_row and not compare_rows(r, tgt_row, plan.name):
                            plan.rows_conflicting += 1
                            plan.conflicts.append({
                                "pk": r[pk_col],
                                "source": serialize_row_for_log(r),
                                "target": serialize_row_for_log(tgt_row),
                            })
                            continue
                        continue
                    r2 = dict(r)
                    for jc in json_cols:
                        r2[jc] = serialize_json_for_pg(r2.get(jc))
                    # Coerce integer 0/1 to Python bool for boolean columns
                    r2 = coerce_booleans(r2, plan.name)
                    rows_to_insert.append(r2)

                if rows_to_insert:
                    # Insert preserving PKs - quote reserved column names
                    cols = list(rows_to_insert[0].keys())
                    quoted_cols = [quote_column(c, plan.name) for c in cols]
                    placeholders = ", ".join(f":{c}" for c in cols)
                    col_list = ", ".join(quoted_cols)
                    insert_sql = text(
                        f"INSERT INTO {plan.name} ({col_list}) VALUES ({placeholders})"
                    )
                    conn.execute(insert_sql, rows_to_insert)
                    print(f"  Inserted {len(rows_to_insert)} new rows into {plan.name}")
                else:
                    print(f"  SKIP {plan.name} (no new rows)")

        print("  All inserts committed.")
    except SQLAlchemyError as e:
        report.error = f"Migration failed: {e}"
        print(f"  FAILED: {e}")
        print("  Transaction rolled back. No data was written to target.")
        return report
    print()

    # Phase 5: post-migration verification + sequence reset
    print("[4/5] Resetting PostgreSQL sequences...")
    for table in SEQUENCE_RESET_TABLES:
        pk_col = fetch_pk_column(src_insp, table)
        seq = reset_sequence(target_engine, "public", table, pk_col)
        if seq:
            report.sequences_reset.append(seq)
            print(f"  Reset sequence for {table}.{pk_col} → {seq}")
    print()

    print("[5/5] Post-migration verification...")
    for plan in plans:
        src_count = plan.source_count
        with target_engine.connect() as conn:
            tgt_count = conn.execute(
                text(f"SELECT COUNT(*) FROM {plan.name}")
            ).scalar()
        report.post_row_counts[plan.name] = (src_count, tgt_count)
        ok = "✓" if tgt_count >= src_count else "✗"
        print(f"  {ok} {plan.name}: source={src_count} target={tgt_count}")

    # JSONB structural validation
    for table, cols in JSONB_COLUMNS.items():
        for col in cols:
            with target_engine.connect() as conn:
                cnt = conn.execute(
                    text(
                        f"SELECT COUNT(*) FROM {table} WHERE {col} IS NOT NULL "
                        f"AND jsonb_typeof({col}) IS NOT NULL"
                    )
                ).scalar()
            report.jsonb_validated[f"{table}.{col}"] = cnt

    # Unexpected target rows: any target row whose PK is NOT in source
    for table in MIGRATION_ORDER:
        pk_col = fetch_pk_column(src_insp, table)
        with target_engine.connect() as conn:
            src_pks = {
                r[0]
                for r in conn.execute(text(f"SELECT id FROM {table}")).fetchall()
            }
            # Wait — we just wrote into target; source engine has source.
        # Compare target vs source directly:
        tgt_pks = set(fetch_target_pks(target_engine, table, pk_col).keys())
        src_pks = {r[pk_col] for r in fetch_source_rows(source_engine, table)}
        extra = tgt_pks - src_pks
        if extra:
            report.unexpected_target_rows.append(
                f"{table}: {len(extra)} extra PK(s) not in source"
            )

    # SELECT 1 final
    with target_engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    report.success = True
    report.finished_at = datetime.utcnow().isoformat() + "Z"
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrate SQLite data to Supabase PostgreSQL."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Validate and plan only. Default mode.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Actually perform the migration.",
    )
    parser.add_argument(
        "-y", "--yes",
        action="store_true",
        default=False,
        help="Non-interactive confirmation for --apply.",
    )
    args = parser.parse_args()

    dry_run = not args.apply

    if args.apply and not args.yes:
        confirm = input("Type 'migrate' to confirm --apply: ")
        if confirm.strip().lower() != "migrate":
            print("Aborted.")
            return 1

    report = migrate(dry_run=dry_run)

    print()
    print("=" * 70)
    print("REPORT")
    print("=" * 70)
    print(f"Mode: {'DRY-RUN' if report.dry_run else 'APPLY'}")
    print(f"Success: {report.success}")
    if report.error:
        print(f"Error: {report.error}")
    print(f"Tables planned: {len(report.tables_planned)}")
    print(f"Rows to insert / inserted: {report.inserted_rows}")
    print(f"Rows identical-skipped: {report.skipped_rows}")
    print(f"Rows conflicting: {report.conflict_rows}")
    print(f"Sequences reset: {len(report.sequences_reset)}")
    if report.jsonb_validated:
        print("JSONB non-null counts:")
        for k, v in report.jsonb_validated.items():
            print(f"  {k}: {v}")
    if report.unexpected_target_rows:
        print("Unexpected target rows:")
        for u in report.unexpected_target_rows:
            print(f"  {u}")

    return 0 if report.success else 2


if __name__ == "__main__":
    sys.exit(main())
