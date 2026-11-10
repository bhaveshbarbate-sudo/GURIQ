# GURIQ Phase 2.5 — PostgreSQL Verification Guide

## Prerequisites

- Docker Desktop or Docker Engine with `docker-compose`
- Python 3.11+ with project dependencies (`pip install -r requirements.txt`)
- Alembic configured (`alembic.ini` at repo root)

## Quick Start

```bash
cd backend/scripts

# Start PostgreSQL container
docker-compose up -d

# Wait for healthcheck (or run pg_isready manually)
docker exec guriq-rls-test pg_isready -U postgres

# Run bootstrap migration (creates guriq_app and guriq_migration roles)
GURIQ_APP_PASSWORD="guriq_app_test_password_2024_secure" \
GURIQ_MIGRATION_PASSWORD="guriq_migration_test_password_2024_secure" \
ALEMBIC_BOOTSTRAP=1 \
DATABASE_URL="postgresql://postgres:testpass123@localhost:5432/guriq_rls_test" \
alembic upgrade head

# Verify roles
docker exec guriq-rls-test psql -U postgres -d guriq_rls_test -c "
SELECT rolname, rolsuper, rolbypassrls, rolcanlogin, rolinherit
FROM pg_roles WHERE rolname IN ('guriq_app', 'guriq_migration', 'postgres');
"

# Verify ownership
docker exec guriq-rls-test psql -U postgres -d guriq_rls_test -c "
SELECT c.relname, r.rolname as owner
FROM pg_class c
JOIN pg_roles r ON c.relowner = r.oid
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE n.nspname = 'public' AND c.relkind = 'r'
ORDER BY c.relname;
"

# Verify RLS policies
docker exec guriq-rls-test psql -U postgres -d guriq_rls_test -c "
SELECT pol.polname, c.relname, pol.polcmd, pol.polqual, pol.polwithcheck,
       array_agg(r.rolname) as target_roles
FROM pg_policy pol
JOIN pg_class c ON pol.polrelid = c.oid
JOIN pg_namespace n ON c.relnamespace = n.oid
LEFT JOIN pg_roles r ON r.oid = ANY(pol.polroles)
WHERE n.nspname = 'public'
GROUP BY pol.polname, c.relname, pol.polcmd, pol.polqual, pol.polwithcheck
ORDER BY c.relname, pol.polname;
"

# Verify FORCE RLS
docker exec guriq-rls-test psql -U postgres -d guriq_rls_test -c "
SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
FROM pg_class c
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE n.nspname = 'public' AND c.relkind = 'r'
ORDER BY c.relname;
"

# Test runtime connection
docker exec guriq-rls-test psql -U guriq_app -d guriq_rls_test -c "SELECT session_user, current_user"

# Test migration connection
docker exec guriq-rls-test psql -U guriq_migration -d guriq_rls_test -c "SELECT session_user, current_user"

# Run RLS isolation tests
python -m pytest backend/tests/test_rls_isolation.py -v --no-cov

# Run security tests
python -m pytest backend/tests/test_security_fixes.py -v --no-cov

# Test subsequent migration (as guriq_migration)
GURIQ_APP_PASSWORD="guriq_app_test_password_2024_secure" \
GURIQ_MIGRATION_PASSWORD="guriq_migration_test_password_2024_secure" \
DATABASE_URL="postgresql://guriq_migration:guriq_migration_test_password_2024_secure@localhost:5432/guriq_rls_test" \
alembic current

# Cleanup
docker-compose down -v
```

## Expected Results

### Role Attributes
| Role | rolsuper | rolbypassrls | rolcanlogin | rolinherit |
|------|----------|--------------|-------------|------------|
| postgres | t | t | t | t |
| guriq_app | f | f | t | f |
| guriq_migration | f | f | t | f |

### Table Ownership
All tables should be owned by `guriq_migration` after migration 0006 runs.

### RLS Policies
- **User-scoped tables** (users, profiles, evidence, missions, etc.):
  - `rls_<table>_user_isolation` — USING `user_id = NULLIF(current_setting('app.current_user_id', true), '')::int`
  - `rls_<table>_service_bypass` — USING `current_setting('app.current_user_id', true) = ''`
  - FORCE RLS = true
- **Global content tables** (skill_identity, topic, concept, etc.):
  - `rls_<table>_service_bypass` — USING `current_setting('app.current_user_id', true) = ''`
  - FORCE RLS = false (but RLS enabled with service-bypass only)

### Connection Tests
- **guriq_app**: `session_user = guriq_app`, `current_user = guriq_app`
- **guriq_migration**: `session_user = guriq_migration`, `current_user = guriq_migration`

### RLS Isolation Tests
All 10 tests in `test_rls_isolation.py` should pass:
1. users table isolation
2. profiles table isolation
3. missions table isolation
4. evidence table isolation
5. transaction locality (no leak after commit)
6. empty context no cast error
7. unset context fail closed
8. user A cannot read B evidence
9. user can access own evidence
10. service bypass works

## Production Credential Provisioning

**NEVER** hardcode passwords in migrations or source code.

For production (Render):
1. Generate secure passwords:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
2. Set in Render dashboard as environment variables:
   - `GURIQ_APP_PASSWORD`
   - `GURIQ_MIGRATION_PASSWORD`
3. Update `DATABASE_URL` to use `guriq_app` user for runtime
4. For migrations (CI/CD or manual):
   - Set `ALEMBIC_BOOTSTRAP=1` for first run only
   - Use `guriq_migration` user for subsequent migrations

## Troubleshooting

### Migration fails with "permission denied"
- Check that `guriq_migration` owns the tables (run ownership verification)
- Ensure `ALEMBIC_BOOTSTRAP=1` for first migration run

### RLS tests fail with "no such table"
- Run `alembic upgrade head` first to create tables
- Ensure you're connected as `guriq_app` (not postgres)

### Service bypass not working
- Check that `set_user_context(session, None)` is called (sets empty string)
- Verify policy: `USING (current_setting('app.current_user_id', true) = '')`

### Docker connection refused
- Ensure Docker daemon is running
- Check port 5432 not in use
- Verify container health: `docker ps`