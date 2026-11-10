# P1-B Isolated Evidence Fix — Deployment Report
**Date:** 2026-10-13
**Status:** ✅ DEPLOYED TO PRODUCTION

---

## Commit Information

| Field | Value |
|-------|-------|
| **Starting SHA** | `633d17e fix: finalize GURIQ beta release readiness fixes` |
| **Final SHA** | `5a349de fix: correct evidence version lookup recursion` |
| **Branch** | `master` → `origin/master` |
| **Push Status** | ✅ Successful (no force-push) |
| **Render Deploy ID** | `dep-db70q70jo6nc7389ouag` |
| **Deploy Status** | ✅ `live` |
| **Deploy Started** | 2026-10-13T10:51:08Z |
| **Deploy Finished** | 2026-10-13T10:52:47Z (~99s) |

---

## Committed Files

```
M backend/app/modules/content/router.py  (2 insertions, 1 deletion)
```

**No other files were staged or committed.**

---

## The Fix

**Root Cause:** Naming collision in `router.py` — the router function `get_evidence_by_version()` (line 388) was calling itself recursively instead of the imported persistence function, causing infinite recursion → stack overflow → HTTP 500.

**Change:**
```python
# Line 22 — import with alias
- from app.modules.content.persistence import get_evidence_by_version
+ from app.modules.content.persistence import get_evidence_by_version as get_evidence_by_version_fn

# Line 394 — call the aliased function
- evidence = get_evidence_by_version(current_user, exercise_version_id)
+ evidence = get_evidence_by_version_fn(current_user, exercise_version_id)
```

---

## Local Test Results

| Test | Result |
|------|--------|
| `test_get_evidence_by_version` | ✅ PASSED |
| `test_router_evaluates_from_solution_data_not_content_json` | ✅ PASSED |
| `git diff --check` | ✅ No whitespace issues |

**Pre-existing failures (not caused by this fix):**
- `test_get_user_evidence` — duplicate evidence records in test fixtures
- `test_get_user_evidence_filtered` — missing `difficulty` field in `ExerciseContent` fixture
- `test_get_evidence_by_version_none` — test isolation issue with shared fixtures

---

## Production Verification Results

### Test 1: Owner requesting own evidence
**Request:** `GET /api/v1/content/evidence/version/483ec73f-8bba-5731-b0ac-0dbcd298f280` with valid auth
**Result:** ✅ **200 OK** — Returns evidence record with all fields

### Test 2: Non-owner requesting another user's evidence
**Request:** Same endpoint with different user's token
**Result:** ✅ **404 Not Found** — Ownership enforced correctly ("No evidence found")

### Test 3: Malformed UUID
**Request:** `GET /api/v1/content/evidence/version/invalid-uuid`
**Result:** ✅ **422 Unprocessable Content** — UUID validation at framework level

### Test 4: Unknown version (zero UUID, no evidence)
**Request:** `GET /api/v1/content/evidence/version/00000000-0000-0000-0000-000000000000`
**Result:** ✅ **404 Not Found** — "No evidence found for this exercise version."

### Test 5: Backend health check
**Result:** ✅ `{"status":"healthy","service":"GURIQ API"}`

---

## Remaining Issues

### P1-A: Nova AI Chat — UNRESOLVED (Infrastructure)
**Status:** Still returns HTTP 500 after deployment
**Root Cause:** `FREELLM_API_BASE` not configured in Render environment variables. Code defaults to `http://localhost:3001/v1` which is unreachable from Render's cloud infrastructure.
**Required Action:** Set `FREELLM_API_BASE=https://freellmapi-bhavesh.onrender.com/v1` and `FREELLM_API_KEY=<key>` in Render dashboard.
**Note:** The deployed `freellmapi-bhavesh.onrender.com` uses dashboard session tokens, not API keys. A deployment configuration change is needed on the FreeLLMAPI side.

### P2-C: Exercise Submission
**Status:** ✅ WORKING CORRECTLY
**Verified:** Both correct and incorrect answers are evaluated properly without awarding XP.

---

## Synthetic Test Accounts Created During Verification

These accounts were created for production testing and should be cleaned up:
- `verifyp1b123@gmail.com` (user_id: 116)
- `verifyp1b2@gmail.com` (user_id: 117)

**Cleanup Plan:** Delete these users via the admin panel or direct database deletion when ready.

---

## Summary

| Incident | Status | Notes |
|----------|--------|-------|
| P1-A: Nova AI Chat 500 | ❌ Unresolved | Requires Render env var configuration |
| P1-B: Evidence-by-Version 500 | ✅ FIXED & DEPLOYED | Naming collision resolved |
| P2-C: Exercise Submission | ✅ Verified | Works correctly with proper request format |

**GURIQ is NOT beta-ready** — P1-A (Nova AI) remains broken. Only P1-B has been remediated in this release.

---

Report generated: 2026-10-13
Investigator: Claude Code (Agnes)
Repository: C:\Users\bhave\GURIQ
Branch: master
