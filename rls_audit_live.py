#!/usr/bin/env python3
"""RLS Security Audit - Query live Supabase database"""
import psycopg2
import sys

def execute_query(query, params=None):
    """Execute a query and return results"""
    # Password contains @ so we use connect() with parameters
    conn = psycopg2.connect(
        host="aws-0-ap-northeast-1.pooler.supabase.com",
        port=6543,
        database="postgres",
        user="postgres.tuayiqyqxvsiysivexmk",
        password="@iAMTHEBHAVESH"
    )
    try:
        cur = conn.cursor()
        cur.execute(query, params or {})
        if cur.description:
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return cols, rows
        return None, None
    finally:
        cur.close()
        conn.close()

print("=== RLS SECURITY AUDIT - LIVE PRODUCTION DATABASE ===\n")

# 1. Check RLS status on all tables
print("1. RLS STATUS ON ALL PUBLIC TABLES:")
print("-" * 80)
cols, rows = execute_query("""
    SELECT
        n.nspname as schema,
        c.relname as table,
        c.relrowsecurity as rls_enabled,
        c.relforcerowsecurity as force_rls
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
    AND c.relkind = 'r'
    ORDER BY c.relname
""")

print(f"{'TABLE':<40} {'RLS ENABLED':<12} {'FORCE RLS':<10}")
print("-" * 80)
for row in rows:
    table, rls, force = row[1], row[2], row[3]
    print(f"{table:<40} {str(rls):<12} {str(force):<10}")

print("\n")

# 2. Get all policies
print("2. ALL POLICIES:")
print("-" * 80)
cols, rows = execute_query("""
    SELECT
        pol.polname as policy_name,
        n.nspname as schema,
        c.relname as table,
        CASE pol.polcmd
            WHEN 'r' THEN 'SELECT'
            WHEN 'a' THEN 'INSERT'
            WHEN 'w' THEN 'UPDATE'
            WHEN 'd' THEN 'DELETE'
            ELSE 'ALL'
        END as command,
        CASE WHEN pol.polroles = '{}' THEN 'PUBLIC'
             ELSE array_to_string(pol.polroles, ',')
        END as roles,
        pg_get_expr(pol.polqual, pol.polrelid) as using_expr,
        pg_get_expr(pol.polwithcheck, pol.polrelid) as check_expr
    FROM pg_policy pol
    JOIN pg_class c ON c.oid = pol.polrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
    ORDER BY c.relname, pol.polname
""")

print(f"{'TABLE':<30} {'POLICY':<35} {'CMD':<8} {'ROLES':<15} {'USING':<60}")
print("-" * 150)
for row in rows:
    table, policy, cmd, roles, using, check = row[2], row[0], row[3], row[4], row[5], row[6]
    using_short = (using[:57] + "...") if using and len(using) > 60 else (using or "")
    print(f"{table:<30} {policy:<35} {cmd:<8} {roles:<15} {using_short:<60}")

print("\n")

# 3. Check grants
print("3. TABLE GRANTS (public schema):")
print("-" * 80)
cols, rows = execute_query("""
    SELECT
        n.nspname as schema,
        c.relname as table,
        grantee,
        privilege_type
    FROM information_schema.role_table_grants
    WHERE table_schema = 'public'
    AND grantee IN ('anon', 'authenticated', 'service_role', 'postgres', 'PUBLIC')
    ORDER BY c.relname, grantee, privilege_type
""")

print(f"{'TABLE':<30} {'GRANTEE':<15} {'PRIVILEGE':<15}")
print("-" * 80)
for row in rows:
    print(f"{row[1]:<30} {row[2]:<15} {row[3]:<15}")

print("\n")

# 4. Check if tables are exposed via PostgREST (REST API)
print("4. TABLES EXPOSED VIA POSTGREST (REST API):")
print("-" * 80)
cols, rows = execute_query("""
    SELECT
        n.nspname as schema,
        c.relname as table,
        CASE
            WHEN EXISTS (
                SELECT 1 FROM information_schema.role_table_grants rtg
                WHERE rtg.table_schema = n.nspname
                AND rtg.table_name = c.relname
                AND rtg.grantee IN ('anon', 'authenticated')
                AND rtg.privilege_type = 'SELECT'
            ) THEN 'EXPOSED'
            ELSE 'NOT EXPOSED'
        END as api_exposure,
        has_table_privilege('anon', c.oid, 'SELECT') as anon_select,
        has_table_privilege('authenticated', c.oid, 'SELECT') as auth_select
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
    AND c.relkind = 'r'
    ORDER BY c.relname
""")

print(f"{'TABLE':<40} {'API EXPOSURE':<15} {'ANON SELECT':<12} {'AUTH SELECT':<12}")
print("-" * 80)
for row in rows:
    print(f"{row[1]:<40} {row[2]:<15} {str(row[3]):<12} {str(row[4]):<12}")

print("\n")

# 5. Check for tables with RLS enabled but NO policies
print("5. TABLES WITH RLS ENABLED BUT NO POLICIES:")
print("-" * 80)
cols, rows = execute_query("""
    SELECT c.relname as table
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
    AND c.relkind = 'r'
    AND c.relrowsecurity = true
    AND NOT EXISTS (
        SELECT 1 FROM pg_policy pol WHERE pol.polrelid = c.oid
    )
    ORDER BY c.relname
""")

if rows:
    for row in rows:
        print(f"  ! {row[0]} - RLS ENABLED but NO POLICIES (blocks ALL access!)")
else:
    print("  OK - No tables with RLS enabled but no policies")

print("\n")

# 6. Check for overly permissive policies (USING true / CHECK true)
print("6. OVERLY PERMISSIVE POLICIES (USING true / CHECK true):")
print("-" * 80)
cols, rows = execute_query("""
    SELECT
        n.nspname as schema,
        c.relname as table,
        pol.polname as policy_name,
        pg_get_expr(pol.polqual, pol.polrelid) as using_expr,
        pg_get_expr(pol.polwithcheck, pol.polrelid) as check_expr
    FROM pg_policy pol
    JOIN pg_class c ON c.oid = pol.polrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
    AND (pg_get_expr(pol.polqual, pol.polrelid) = 'true'
         OR pg_get_expr(pol.polwithcheck, pol.polrelid) = 'true')
    ORDER BY c.relname, pol.polname
""")

if rows:
    for row in rows:
        print(f"  ! {row[1]}.{row[2]} - USING: {row[3]}, CHECK: {row[4]}")
else:
    print("  OK - No overly permissive policies found")

print("\n")

# 7. Check for tables with no RLS at all (vulnerable)
print("7. TABLES WITH NO RLS (POTENTIALLY VULNERABLE):")
print("-" * 80)
cols, rows = execute_query("""
    SELECT c.relname as table
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
    AND c.relkind = 'r'
    AND c.relrowsecurity = false
    ORDER BY c.relname
""")

vuln_tables = [r[0] for r in rows]
if vuln_tables:
    for t in vuln_tables:
        print(f"  ! {t} - NO RLS")
else:
    print("  OK - All tables have RLS enabled")

print("\n")

# 8. Specifically check the previously flagged tables
print("8. PREVIOUSLY FLAGGED TABLES (from prior security report):")
print("-" * 80)
flagged_tables = ['concept', 'exercise_identity', 'exercise_publication', 'alembic_version', 'onboarding_states']
for t in flagged_tables:
    cols, rows = execute_query("""
        SELECT
            c.relname as table,
            c.relrowsecurity as rls_enabled,
            c.relforcerowsecurity as force_rls,
            COUNT(pol.oid) as policy_count
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        LEFT JOIN pg_policy pol ON pol.polrelid = c.oid
        WHERE n.nspname = 'public' AND c.relname = %s
        GROUP BY c.relname, c.relrowsecurity, c.relforcerowsecurity
    """, (t,))
    if rows:
        r = rows[0]
        print(f"  {r[0]:<25} RLS: {r[1]}  FORCE: {r[2]}  POLICIES: {r[3]}")
    else:
        print(f"  {t:<25} TABLE NOT FOUND")

print("\n")

# 9. Check realtime publication
print("9. REALTIME PUBLICATION:")
print("-" * 80)
cols, rows = execute_query("""
    SELECT
        schemaname,
        tablename
    FROM pg_publication_tables
    WHERE pubname = 'supabase_realtime'
    ORDER BY tablename
""")

if rows:
    for row in rows:
        print(f"  {row[0]}.{row[1]}")
else:
    print("  No tables in realtime publication")

print("\n")

# 10. Count stats
print("10. SUMMARY STATISTICS:")
print("-" * 80)
cols, rows = execute_query("SELECT COUNT(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r'")
total_tables = rows[0][0] if rows else 0
print(f"  Total public tables: {total_tables}")

cols, rows = execute_query("SELECT COUNT(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relrowsecurity = true")
rls_enabled = rows[0][0] if rows else 0
print(f"  Tables with RLS enabled: {rls_enabled}")

cols, rows = execute_query("SELECT COUNT(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relrowsecurity = true AND c.relforcerowsecurity = true")
force_rls = rows[0][0] if rows else 0
print(f"  Tables with FORCE RLS: {force_rls}")

cols, rows = execute_query("SELECT COUNT(*) FROM pg_policy pol JOIN pg_class c ON c.oid = pol.polrelid JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public'")
total_policies = rows[0][0] if rows else 0
print(f"  Total policies across all tables: {total_policies}")

print("\n=== AUDIT COMPLETE ===")