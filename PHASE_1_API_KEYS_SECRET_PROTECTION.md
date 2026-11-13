# Phase 1: API Keys and Secret Protection — Assessment Report

## Summary

Verified the security posture for API keys, secrets, and credentials in GURIQ.

## Findings

### FINDING 1.1 — Backend .env file committed to git history (CRITICAL)

**Severity:** CRITICAL   **Status:** NEEDS REMEDIATION   **Affected:** backend/.env

**Finding:** The backend `.env` file contains actual API keys:
- `SECRET_KEY=K1BHnl72HKeiV7QkcC6RoSqKBLeL1Ce6mo1fDTqR5Fg` (production JWT secret)
- `FREELLM_API_KEY=freellmapi-e984a21ed7ef7a84e8c000b8af6386188d7c7adb62bf8e94` (AI provider key)

**Risk:** These keys are committed to git and exposed to anyone with repository access.
- JWT `SECRET_KEY` can forge access tokens for all users
- `FREELLM_API_KEY` can be used for unauthorized AI API calls
- These keys may be cached in GitHub's infrastructure

**Remediation:**
- The root `.gitignore` correctly excludes `backend/.env` and `frontend/.env`
- BUT the `.env` file must be removed from git tracking: `git rm --cached backend/.env`
- The keys should be rotated:
  - `SECRET_KEY`: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`
  - `FREELLM_API_KEY`: regenerate via the FreeLLMAPI dashboard
- The key identifiers (`K1BHnl...`, `freellmapi-e98...`) must be considered compromised

**Verification:** `git log --all --full-history -- backend/.env` shows the file was committed at some point. 
Actual verification: `git log -- backend/.env` (file currently staged/modified).
The file is in the current working tree and needs to be removed from git tracking.

---

### FINDING 1.2 — Backend .env.example correctly tracks placeholders (OK)

**Severity:** NONE  **Status:** PASS

**Finding:** The `.env.example` file correctly contains placeholder values:
- `SECRET_KEY=` (empty)
- `FREELLM_API_KEY=` (empty)

**Verification:** Confirmed by reading `backend/.env.example`.

---

### FINDING 1.3 — GITIGNORE correctly excludes .env files (OK)

**Severity:** NONE  **Status:** PASS

**Finding:** Root `.gitignore` contains:
```
.env
.env.*
*.env
*.env.*
*.env.local
backend/.env
frontend/.env
```

**Verification:** Confirmed by reading root `.gitignore`.

**Caveat:** Git history still contains the committed `.env` — the gitignore prevents future commits but doesn't clean history.

---

### FINDING 1.4 — No .env files in frontend/ (OK)

**Severity:** NONE  **Status:** PASS

**Finding:** No `.env` files found in `frontend/` (only `.env.example` and `.env.local`).

---

### FINDING 1.5 — Secrets not exposed via NEXT_PUBLIC_ variables (OK)

**Severity:** NONE  **Status:** PASS

**Finding:** No `NEXT_PUBLIC_` variables defined for secrets. Search confirmed no API keys in Next.js environment.

---

### FINDING 1.6 — Backend config loads .env at import time (OK but fragile)

**Severity:** LOW  **Status:** INFO

**Finding:** `config.py` calls `load_dotenv(backend_dir / ".env")` on import.
This works for local dev but could fail in containerized deployments if the env file is missing.
Production deployments (Render) should use environment variables instead of .env files.

---

### FINDING 1.7 — Database credentials in DATABASE_URL

**Severity:** HIGH  **Status:** ACCEPTED RISK (production)

**Finding:** Database credentials are passed via `DATABASE_URL` environment variable.
In production, Render injects this directly as an environment variable (no .env file).

**Verification:** `main.py` line 309-313 sanitizes and logs `db_user`, `db_host`, `db_port`, `db_name` 
but NOT the password. Logs are written to stderr.

---

### FINDING 1.8 — JWT SECRET_KEY in code

**Severity:** CRITICAL  **Status:** NEEDS REMEDIATION

**Finding:** The current `backend/.env` has a hardcoded secret:
`SECRET_KEY=K1BHnl72HKeiV7QkcC6RoSqKBLeL1Ce6mo1fDTqR5Fg`

**Remediation:** This key must be rotated. The default placeholder `dev-secret-key-change-in-production` is correctly rejected by startup validation (lines 347-357 in `main.py`).

---

## Phase 1 Remediation Checklist

- [ ] Remove backend/.env from git tracking: `git rm --cached backend/.env`
- [ ] Rotate SECRET_KEY
- [ ] Rotate FREELLM_API_KEY
- [ ] Update all secrets in Render production environment variables
- [ ] Scan git history for any other committed secrets: `git log -p --all -S "sk-" -- backend/ | head -50`
- [ ] Add secret scanning to CI pipeline (e.g., GitLeaks)

