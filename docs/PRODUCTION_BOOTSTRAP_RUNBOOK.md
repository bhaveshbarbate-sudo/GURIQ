# GURIQ Production Bootstrap Runbook

**Version:** 1.0  
**Applies to:** Phase 2.2 Security Release (migrations 0006, 0007)  
**Branch:** `release/phase2.2-security`  
**Commit:** `cd027e6` + remediation commit

---

## Overview

This runbook documents the **one-time privileged bootstrap procedure** required to deploy migrations 0006 and 0007 to a fresh PostgreSQL database. These migrations establish the role architecture (`guriq_app`, `guriq_migration`) and remediate the service-bypass RLS vulnerability.

**Critical:** The bootstrap procedure uses the `postgres` superuser identity via `ALEMBIC_BOOTSTRAP=1`. This must be **removed immediately after migration 0006 succeeds**.

---

## Prerequisites

### 1. Verified Production Database Backup

- Take a **full logical backup** (`pg_dump`) of the production database
- Verify backup integrity with `pg_restore --list`
- Store backup in a secure, separate location (not Render's automatic backups)

### 2. Secure Password Generation

Generate two cryptographically secure passwords:

```bash
# guriq_app password (runtime role)
GURIQ_APP_PASSWORD=$(openssl rand -base64 32 | tr -d '\n')

# guriq_migration password (migration role)
GURIQ_MIGRATION_PASSWORD=$(openssl rand -base64 32 | tr -d '\n')
```

**Storage:** Save both passwords in a password manager (1Password, Bitwarden, etc.) with labels:
- `GURIQ Production: guriq_app`
- `GURIQ Production: guriq_migration`

**Never:**
- Commit passwords to version control
- Include passwords in logs, CI output, or documentation
- Reuse passwords across environments

---

## Required Render Environment Variables

### Initial Bootstrap Deploy (one-time)

| Variable | Value | Notes |
|----------|-------|-------|
| `DATABASE_URL` | `postgresql://postgres:...@host:port/db` | Render-managed, sync=false |
| `SECRET_KEY` | Generated secret | sync=false |
| `FREELLM_API_KEY` | From FreeLLM API | sync=false |
| `FREELLM_API_BASE` | `https://freellmapi-bhavesh.onrender.com/v1` | |
| `GURIQ_APP_PASSWORD` | **Generated above** | sync=false, **REQUIRED for 0006** |
| `GURIQ_MIGRATION_PASSWORD` | **Generated above** | sync=false, **REQUIRED for 0006** |
| `ALEMBIC_BOOTSTRAP` | `1` | **REQUIRED for 0006 only** |
| `AUTH_COOKIE_SECURE` | `true` | |
| `AI_PROVIDER` | `freellmapi` | |
| `CORS_ORIGINS` | `https://guriq-frontend-guriq.vercel.app,https://guriq-frontend.vercel.app,https://guriq-frontend-lb4h94cxx-guriq.vercel.app` | |
| `DEBUG` | `false` | |

### Post-Bootstrap Deploy (all subsequent deploys)

| Variable | Value | Notes |
|----------|-------|-------|
| `DATABASE_URL` | Same | |
| `SECRET_KEY` | Same | |
| `FREELLM_API_KEY` | Same | |
| `FREELLM_API_BASE` | Same | |
| `GURIQ_APP_PASSWORD` | **Same as bootstrap** | **Must match exactly** |
| `GURIQ_MIGRATION_PASSWORD` | **Same as bootstrap** | **Must match exactly** |
| `ALEMBIC_BOOTSTRAP` | **REMOVE / UNSET** | **Critical: must not be present** |
| `AUTH_COOKIE_SECURE` | `true` | |
| `AI_PROVIDER` | `freellmapi` | |
| `CORS_ORIGINS` | Same | |
| `DEBUG` | `false` | |

---

## Bootstrap Procedure

### Step 1: Configure Initial Environment

In Render dashboard → `guriq-backend` service → Environment:

1. Add `GURIQ_APP_PASSWORD` (value from password manager)
2. Add `GURIQ_MIGRATION_PASSWORD` (value from password manager)
3. Add `ALEMBIC_BOOTSTRAP` = `1`
4. **Do not deploy yet** — verify all variables are set

### Step 2: Trigger Initial Deployment

1. In Render, click **Manual Deploy** → **Deploy latest commit**
2. Monitor deploy logs closely

### Step 3: Verify Bootstrap Logs (First Deployment)

**Expected log output (stderr):**

```
[BOOTSTRAP] *************************************************************
[BOOTSTRAP] ALEMBIC_BOOTSTRAP=1 DETECTED — PRIVILEGED MIGRATION MODE ACTIVE
[BOOTSTRAP] Migrations will run as postgres superuser (DATABASE_URL identity).
[BOOTSTRAP] This is required ONLY for initial migration 0006 (role creation).
[BOOTSTRAP] AFTER 0006 SUCCEEDS, REMOVE ALEMBIC_BOOTSTRAP=1 FROM ENVIRONMENT.
[BOOTSTRAP] Leaving it enabled allows superuser DDL and bypasses NOBYPASSRLS.
[BOOTSTRAP] *************************************************************
...
[lifespan] alembic upgrade target=0006_role_arch_nobypassrls bootstrap=True
[lifespan] alembic upgrade target=0006_role_arch_nobypassrls OK
```

**Migration 0006 success indicator:**

```
Migration 0006 completed: roles created, ownership transferred, FORCE RLS on user tables only
```

**CRITICAL: Migration 0007 must NOT appear in first deployment logs.** If you see "Migration 0007 completed successfully" or any 0007-related output, the bootstrap did not stop at 0006 — investigate immediately.

### Step 4: Immediate Post-Bootstrap Actions

**Within 5 minutes of successful first deploy:**

1. In Render dashboard → Environment:
   - **Remove** `ALEMBIC_BOOTSTRAP` (delete the variable entirely)
   - Keep `GURIQ_APP_PASSWORD` and `GURIQ_MIGRATION_PASSWORD`
2. Trigger a **second deploy** (Manual Deploy → Deploy latest commit)
3. Verify second deploy logs **do NOT contain** `[BOOTSTRAP]` warnings
4. Verify logs show migration using guriq_migration:
   ```
   [lifespan] alembic upgrade target=head bootstrap=False
   [lifespan] alembic upgrade target=head OK
   Migration 0007 completed successfully
   ```

---

## Two-Deployment Sequence Summary

| Phase | Deployment | ALEMBIC_BOOTSTRAP | Target | Connection Identity | Expected Migrations |
|-------|------------|-------------------|--------|---------------------|---------------------|
| 1 | First deploy | `1` (set) | `0006_role_arch_nobypassrls` | postgres superuser (DATABASE_URL) | 0006 ONLY |
| 2 | Second deploy | **unset/removed** | `head` | guriq_migration | 0007 + any remaining |

---

## Verification Checklist

### Role Verification

```sql
-- Connect as postgres superuser
\du
```

| Role | Attributes | Member of |
|------|------------|-----------|
| `guriq_app` | No inheritance, Cannot bypass RLS | {} |
| `guriq_migration` | No inheritance, Cannot bypass RLS | {} |

```sql
-- Verify NOBYPASSRLS
SELECT rolname, rolbypassrls FROM pg_roles WHERE rolname IN ('guriq_app', 'guriq_migration');
-- Both should show: f (false)
```

### FORCE RLS Verification

```sql
-- User-scoped tables (21) should have FORCE RLS
SELECT c.relname
FROM pg_class c
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE n.nspname = 'public'
  AND c.relkind = 'r'
  AND c.relforcerowsecurity = true
ORDER BY c.relname;

-- Expected: 21 tables (users, profiles, missions, evidence, etc.)
-- Global content tables (15) should NOT have FORCE RLS
```

### Service-Bypass Policy Verification

```sql
-- All 36 tables should have exactly ONE service_bypass policy
SELECT c.relname, count(*) as policy_count
FROM pg_policy p
JOIN pg_class c ON p.polrelid = c.oid
JOIN pg_namespace n ON c.relnamespace = n.oid
WHERE n.nspname = 'public'
  AND p.polname LIKE '%service_bypass%'
GROUP BY c.relname
ORDER BY c.relname;

-- Expected: 36 rows, each with policy_count = 1
```

### Security Function Verification

```sql
-- Function exists in guriq_security schema
SELECT proname, pronamespace::regnamespace, proowner::regrole, prosecdef
FROM pg_proc p
JOIN pg_namespace n ON p.pronamespace = n.oid
WHERE n.nspname = 'guriq_security' AND p.proname = 'can_service_bypass';

-- Expected:
-- proname: can_service_bypass
-- pronamespace: guriq_security
-- proowner: guriq_migration
-- prosecdef: f (SECURITY INVOKER)

-- No PUBLIC EXECUTE
SELECT has_function_privilege('public', 'guriq_security.can_service_bypass()', 'EXECUTE');
-- Expected: f

-- guriq_app has EXECUTE (for RLS evaluation), guriq_migration has EXECUTE
SELECT has_function_privilege('guriq_app', 'guriq_security.can_service_bypass()', 'EXECUTE');  -- t
SELECT has_function_privilege('guriq_migration', 'guriq_security.can_service_bypass()', 'EXECUTE');  -- t

-- guriq_migration returns TRUE, guriq_app returns FALSE
SET ROLE guriq_migration;
SELECT guriq_security.can_service_bypass();  -- Expected: t
RESET ROLE;
SET ROLE guriq_app;
SELECT guriq_security.can_service_bypass();  -- Expected: f
RESET ROLE;
```

### guriq_app Privileges Verification

```sql
-- CRUD on user-scoped tables (21)
-- SELECT only on global content tables (15)
-- USAGE on sequences for user-scoped tables
```

---

## Second Deployment Verification

After removing `ALEMBIC_BOOTSTRAP` and redeploying:

1. ✅ No `[BOOTSTRAP]` warnings in logs
2. ✅ `[lifespan] alembic upgrade head OK`
3. ✅ Application serves requests (health check passes)
4. ✅ Runtime connects as `guriq_app` (verify in PostgreSQL `pg_stat_activity`)
5. ✅ RLS isolation works (run `backend/tests/test_rls_isolation.py` against production)

---

## Recovery Procedures

### If Migration 0006 Fails

1. **Do not retry with same passwords** if they may have been exposed in logs
2. Generate new `GURIQ_APP_PASSWORD` and `GURIQ_MIGRATION_PASSWORD`
3. Restore database from backup
4. Update Render env vars with new passwords
5. Keep `ALEMBIC_BOOTSTRAP=1`
6. Redeploy

### If Migration 0007 Fails

1. Migration 0007 is **intentionally irreversible** (downgrade raises `RuntimeError`)
2. **Recovery path:** Restore from backup → re-run 0006 → re-run 0007
3. Do NOT attempt to manually revert policies

### If `ALEMBIC_BOOTSTRAP=1` Left Enabled

1. Immediately remove `ALEMBIC_BOOTSTRAP` from Render environment
2. Redeploy
3. Verify no bootstrap warnings in logs
4. Audit database for any superuser DDL that may have occurred

### If Passwords Need Rotation

1. Generate new passwords
2. Update Render env vars for BOTH passwords simultaneously
3. Run migration to update role passwords:
   ```sql
   ALTER ROLE guriq_app WITH PASSWORD 'new_app_password';
   ALTER ROLE guriq_migration WITH PASSWORD 'new_migration_password';
   ```
4. Redeploy (no bootstrap needed)
5. Update password manager

---

## Irreversible Migration Warning

**Migration 0007 (`0007_remediate_service_bypass_vulnerability`) cannot be safely downgraded.**

The downgrade function explicitly raises:

```
RuntimeError: Migration 0007 is intentionally irreversible. 
The service-bypass vulnerability fix cannot be safely reverted. 
To recover, re-run upgrade from 0006 and re-apply 0007.
```

**Do not attempt to restore the vulnerable policy state.** The only supported recovery is full re-run from migration 0006.

---

## Quick Reference

| Action | Command |
|--------|---------|
| Generate passwords | `openssl rand -base64 32` |
| Backup database | `pg_dump -Fc -f backup.dump $DATABASE_URL` |
| Verify roles | `psql $DATABASE_URL -c "\du"` |
| Check FORCE RLS | `psql $DATABASE_URL -c "SELECT relname FROM pg_class WHERE relforcerowsecurity"` |
| Check policies | `psql $DATABASE_URL -c "SELECT relname, count(*) FROM pg_policy WHERE polname LIKE '%service_bypass%' GROUP BY relname"` |
| Test bypass function | `psql $DATABASE_URL -c "SET ROLE guriq_migration; SELECT guriq_security.can_service_bypass(); RESET ROLE;"` |

---

## Document Control

- **Location:** `docs/PRODUCTION_BOOTSTRAP_RUNBOOK.md`
- **Version:** 1.0
- **No credentials in this document** — passwords stored in password manager only
- **Review before each production deployment**