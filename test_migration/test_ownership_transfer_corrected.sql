-- Test 1: Reproduce Supabase-like non-superuser scenario
-- Create roles similar to Supabase's postgres (rolsuper=false, rolsuper=false, rolcanlogin=true, rolbypassrls=false, rolinherit=false)

-- Create a bootstrap role with limited privileges (not a superuser)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bootstrap_user') THEN
        CREATE ROLE bootstrap_user LOGIN PASSWORD 'bootstrappass' NOBYPASSRLS NOINHERIT;
    ELSE
        ALTER ROLE bootstrap_user WITH PASSWORD 'bootstrappass' NOBYPASSRLS NOINHERIT;
    END IF;
END;
$$;

-- Create guriq_migration role (similar to Supabase's postgres role)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'guriq_migration') THEN
        CREATE ROLE guriq_migration LOGIN PASSWORD 'migpass' NOBYPASSRLS NOINHERIT;
    ELSE
        ALTER ROLE guriq_migration WITH PASSWORD 'migpass' NOBYPASSRLS NOINHERIT;
    END IF;
END;
$$;

-- Create guriq_app role (runtime application role)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'guriq_app') THEN
        CREATE ROLE guriq_app LOGIN PASSWORD 'apppass' NOBYPASSRLS NOINHERIT;
    ELSE
        ALTER ROLE guriq_app WITH PASSWORD 'apppass' NOBYPASSRLS NOINHERIT;
    END IF;
END;
$$;

-- Grant schema usage to both roles
GRANT USAGE ON SCHEMA public TO bootstrap_user;
GRANT USAGE ON SCHEMA public TO guriq_migration;
GRANT USAGE ON SCHEMA public TO guriq_app;

-- Grant CREATE on public schema to bootstrap_user (needed for DDL operations during migration)
GRANT CREATE ON SCHEMA public TO bootstrap_user;

-- Create a test table as bootstrap_user
SET ROLE bootstrap_user;
CREATE TABLE test_table_1 (
    id SERIAL PRIMARY KEY,
    data TEXT
);
CREATE TABLE test_table_2 (
    id SERIAL PRIMARY KEY,
    data TEXT
);

-- Test 1: Ownership transfer WITHOUT SET ROLE membership
SELECT 'Test 1: ALTER OWNER without SET ROLE membership' as test;

-- Check initial ownership
SELECT table_name, obj_description(c.oid) as owner FROM pg_class c
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE c.relkind = 'r' AND n.nspname = 'public' ORDER BY table_name;

-- Attempt to ALTER OWNER to guriq_migration (should fail)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'guriq_migration') THEN
        EXECUTE 'ALTER TABLE test_table_1 OWNER TO guriq_migration';
        RAISE NOTICE 'Ownership transfer succeeded';
    END IF;
END;
$$;

-- Check ownership after failed attempt
SELECT table_name, obj_description(c.oid) as owner FROM pg_class c
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE c.relkind = 'r' AND n.nspname = 'public' ORDER BY table_name;

-- Test 2: Ownership transfer WITH temporary SET ROLE membership
SELECT 'Test 2: ALTER OWNER with temporary SET ROLE membership' as test;

-- Grant SET ROLE privilege to bootstrap_user
-- Note: SET ROLE privilege is granted via GRANT membership
GRANT guriq_migration TO bootstrap_user;

-- Check current user
SELECT current_user as current_user_before;

-- Now try ownership transfer with SET ROLE
DO $$
BEGIN
    EXECUTE 'ALTER TABLE test_table_2 OWNER TO guriq_migration';
    RAISE NOTICE 'Ownership transfer with SET ROLE succeeded';
END;
$$;

-- Check ownership after successful transfer
SELECT table_name, obj_description(c.oid) as owner FROM pg_class c
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE c.relkind = 'r' AND n.nspname = 'public' ORDER BY table_name;

-- Test 3: Verify ownership remains after membership is revoked
SELECT 'Test 3: Verify ownership remains after membership is revoked' as test;

-- Revoke membership (but NOT SET ROLE privilege - that's what we're testing)
REVOKE guriq_migration FROM bootstrap_user;

-- Verify ownership still works (should succeed because we're still in the transaction)
DO $$
BEGIN
    EXECUTE 'ALTER TABLE test_table_1 OWNER TO guriq_migration';
    RAISE NOTICE 'Ownership transfer succeeded after revoking membership';
END;
$$;

-- Check ownership
SELECT table_name, obj_description(c.oid) as owner FROM pg_class c
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE c.relkind = 'r' AND n.nspname = 'public' ORDER BY table_name;

-- Test 4: Verify guriq_migration role attributes
SELECT 'Test 4: Verifying guriq_migration role attributes' as test;
SELECT rolname, rolsuper, rolcanlogin, rolbypassrls, rolinherit FROM pg_roles WHERE rolname = 'guriq_migration';

-- Test 5: Verify bootstrap_user does not have unnecessary privileges
SELECT 'Test 5: Verifying bootstrap_user privileges' as test;
SELECT r.rolname as bootstrap_role, g.rolname as member_of_role, am.admin_option
FROM pg_roles r
JOIN pg_auth_members am ON r.oid = am.member
JOIN pg_roles g ON am.roleid = g.oid
WHERE r.rolname = 'bootstrap_user';

-- Test 6: Clean up
-- First, revoke all memberships
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM bootstrap_user;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM guriq_migration;

-- Drop tables
DROP TABLE IF EXISTS test_table_1 CASCADE;
DROP TABLE IF EXISTS test_table_2 CASCADE;

-- Drop roles
DROP ROLE IF EXISTS guriq_app;
DROP ROLE IF EXISTS guriq_migration;

-- Bootstrap_user cannot be dropped because it has sessions or created objects
-- We'll leave it for manual cleanup or connect as postgres to drop it
SELECT 'Test complete. Bootstrap role cleanup required.' as status;
