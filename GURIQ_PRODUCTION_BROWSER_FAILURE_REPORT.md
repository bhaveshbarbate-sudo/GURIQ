# GURIQ Production Browser Failure Report

**Date:** 2026-11-02  
**Frontend:** https://guriq-frontend.vercel.app  
**Backend:** https://guriq-backend.onrender.com  
**Branch:** master (commit `94ea956`)  
**Investigation Type:** READ-ONLY — no source changes made

---

## Executive Summary

Four production issues were investigated. Two are **confirmed bugs** requiring fixes, one is **working correctly** (possible transient/misreport), and one is a **stale navigation link** to a non-existent page.

| # | Issue | Status | Priority |
|---|-------|--------|----------|
| 1 | Nova CORS (reported blocked) | ✅ Working — tested live, CORS headers present | Low (monitor) |
| 2 | Auth 401s | ⚠️ Partial — endpoints work, token/cookie flow has fragility | Medium |
| 3 | Roadmap 404 | ❌ Not reproducible — endpoint exists, returns 401 without auth | Low (verify) |
| 4 | `/search` & `/notifications` 404 | ❌ Confirmed — pages do not exist, linked from header | **High** |

---

## Investigation A — Nova CORS

### Observed Evidence
Browser reports: `CORS blocked — No Access-Control-Allow-Origin header` on `POST /api/v1/ai/chat`.

### Live Testing Results
```
OPTIONS /api/v1/ai/chat → 200 OK
  access-control-allow-origin: https://guriq-frontend.vercel.app
  access-control-allow-credentials: true
  access-control-allow-methods: GET, POST, PUT, PATCH, DELETE, OPTIONS
  access-control-allow-headers: Accept, Accept-Language, Authorization, Content-Language, Content-Type
  access-control-max-age: 600

POST /api/v1/ai/chat (unauthorized) → 401
  access-control-allow-origin: https://guriq-frontend.vercel.app
  access-control-allow-credentials: true
  www-authenticate: Bearer
```

**CORS is configured correctly and working in production.**

### Root Cause Assessment
The CORS configuration is correct:
- `render.yaml:25` sets `CORS_ORIGINS` to three specific origins (no wildcard `*`)
- `backend/app/config.py:31-48` builds exact origins + wildcard regex for `.vercel.app` subdomains
- `backend/app/main.py:353-363` registers CORSMiddleware with `allow_credentials=True`

**Possible causes of the reported error:**
1. **Transient deployment issue** — A previous commit may have had broken CORS; the current deployed commit (`94ea956`) works.
2. **Preview deployment** — Preview/deployment URLs (e.g., `*-guriq.vercel.app`) may not be in `CORS_ORIGINS` if they changed.
3. **Browser cache** — Old blocked response cached by the browser.
4. **Double `vary` header** — The OPTIONS response includes two separate `vary` headers (one from CORS middleware, one from security headers middleware). This is technically valid but unusual.

### Files
- `backend/app/main.py:353-363` — CORSMiddleware registration
- `backend/app/config.py:31-48` — CORS_ORIGINS configuration
- `render.yaml:24-25` — Production CORS env var

### Proposed Correction
No code change needed. To prevent future issues:
- Consider adding `*.vercel.app` as a wildcard regex origin (already partially done via `config.py` default) for preview deployments.
- Monitor Render logs for CORS errors after future deployments.

### Verification Procedure
Run: `curl -X OPTIONS https://guriq-backend.onrender.com/api/v1/ai/chat -H "Origin: https://guriq-frontend.vercel.app" -H "Access-Control-Request-Method: POST"` — expect `200` with `access-control-allow-origin` header.

---

## Investigation B — Authentication 401s

### Observed Evidence
One or more requests return HTTP 401. Exact endpoint not specified.

### Live Testing Results
```
GET /api/v1/roadmap (no auth) → 401 {"detail":"Invalid authentication credentials."}
GET /api/v1/ai/chat (no auth) → 401 {"detail":"Invalid authentication credentials."}
GET /api/v1/users/me (no auth) → 401 {"detail":"Invalid authentication credentials."}
POST /api/v1/auth/login (invalid creds) → 401 {"detail":"Invalid credentials."}
POST /api/v1/auth/refresh (no cookie) → 401 {"detail":"Authentication required."}
```

All 401s are **expected** when no valid JWT is presented. This is correct security behavior.

### Root Cause Assessment
The 401s are only a problem if they occur **after** the user has logged in. The auth flow has these components:

1. **Login** (`POST /api/v1/auth/login`) — Sets HttpOnly `refresh_token` cookie + returns JWT in JSON body.
2. **Token storage** (`frontend/src/lib/api.ts:55-120`) — Access token stored in-memory + `sessionStorage`.
3. **Auth check** (`frontend/src/lib/auth.tsx:30-50`) — `fetchMe()` calls `GET /api/v1/users/me` with Bearer token.
4. **Token refresh** (`frontend/src/lib/api.ts:122-141`) — On 401, calls `POST /api/v1/auth/refresh` with `credentials: "include"`.

**Potential fragility:**
- If `NEXT_PUBLIC_API_URL` is not set in Vercel, the frontend defaults to `http://localhost:8000` (`frontend/src/lib/api.ts:52`), causing ALL API calls to fail.
- If the refresh token cookie is not sent (cross-site/SameSite issues), the refresh flow fails and the user is stuck logged out.
- `AUTH_COOKIE_SAMESITE=lax` (default in `config.py:23`) — if the frontend is served from a different origin, the cookie may not be sent on cross-site navigations.

### Files
- `frontend/src/lib/api.ts:52` — `API_URL` defaults to localhost
- `frontend/src/lib/api.ts:122-141` — `refreshAccessToken()` function
- `frontend/src/lib/auth.tsx:30-50` — `fetchMe()` session restore logic
- `backend/app/config.py:22-24` — Cookie settings (Samesite=lax, Secure=true)
- `backend/app/modules/auth/router.py:252-315` — Refresh endpoint

### Proposed Correction
1. **Verify `NEXT_PUBLIC_API_URL` is set in Vercel** — This is the most likely root cause if ALL API calls fail. The Vercel project must have this env var set to `https://guriq-backend.onrender.com`.
2. **Consider `SameSite: none` for cross-origin** — If the frontend and backend are on different domains, `SameSite=lax` may block the refresh cookie on some browsers/configurations. Change `AUTH_COOKIE_SAMESITE` to `none` (requires `AUTH_COOKIE_SECURE=true`, which is already set).
3. **Add refresh failure logging** — Currently, refresh failures silently return `null`. Adding server-side log telemetry would help diagnose future auth issues.

### Verification Procedure
1. Check Vercel dashboard for `NEXT_PUBLIC_API_URL` env var.
2. Open browser DevTools → Network → reload the app → check if `GET /api/v1/users/me` returns 200 or 401.
3. Check DevTools → Application → Cookies → confirm `refresh_token` cookie exists for `guriq-backend.onrender.com`.

---

## Investigation C — Roadmap 404

### Observed Evidence
User reports: `GET /api/v1/roadmap returns 404`.

### Live Testing Results
```
GET /api/v1/roadmap (no auth) → 401 Unauthorized (NOT 404)
GET /api/v1/roadmap (with cookie) → 401 (cookie alone doesn't auth; needs Bearer JWT)
```

The endpoint **exists** and is registered in the OpenAPI spec at `/api/v1/roadmap`. It returns 401 (expected without valid JWT), not 404.

### Backend Route Registration
- `backend/app/api/v1/router.py:26` — `api_router.include_router(roadmap_router, prefix="/roadmap")`
- `backend/app/modules/roadmap/router.py:249-289` — `@router.get("")` → `get_roadmap()`

### Root Cause Assessment
The 404 is **not reproducible** on the current production deployment. Possible explanations:
1. **User misread the error** — The actual response is 401, which the browser or frontend error handler may have displayed as a generic "not found" or the user may have conflated the two.
2. **Transient deployment issue** — A previous commit may have had a routing problem; the current code is correct.
3. **Frontend calling wrong path** — The frontend calls `/api/v1/roadmap` (singular), which matches the backend. No mismatch.

### Files
- `backend/app/api/v1/router.py:26` — Router registration
- `backend/app/modules/roadmap/router.py:249-289` — GET endpoint
- `frontend/src/lib/api.ts:385-394` — `getRoadmap()` frontend call
- `frontend/src/app/dashboard/page.tsx:53` — Dashboard calls `getRoadmap().catch(() => null)`

### Proposed Correction
No backend change needed. Investigate whether the frontend error handling for 401→404 confusion exists:
- `frontend/src/lib/api.ts:387-391` catches 404 and returns `null` — this is correct (no roadmap = null).
- If the user sees a 404 error message, it may be from the frontend's error boundary, not the API.

### Verification Procedure
Run: `curl -s -w "%{http_code}" https://guriq-backend.onrender.com/api/v1/roadmap` — expect `401`. Run with valid Bearer token — expect `200` or `404` (no roadmap yet).

---

## Investigation D — Next.js `/search` and `/notifications` 404

### Observed Evidence
`/search?_rsc=...` and `/notifications?_rsc=...` return 404. The `_rsc` parameter confirms these are Next.js React Server Component requests.

### Live Testing Results
```
GET https://guriq-frontend.vercel.app/search → 404 Not Found
GET https://guriq-frontend.vercel.app/notifications → 404 Not Found
```

Both return Next.js's default 404 page (`X-Matched-Path: /404`).

### Root Cause
The header component (`frontend/src/components/layout/header.tsx`) contains links to routes that **do not have corresponding page files**:

```tsx
// frontend/src/components/layout/header.tsx:38-54
<Link href="/search" aria-label="Search">    // ← No frontend/src/app/search/page.tsx
  <Search size={18} />
</Link>

<Link href="/notifications" aria-label="Notifications">  // ← No frontend/src/app/notifications/page.tsx
  <Bell size={18} />
</Link>
```

Confirmed: `frontend/src/app/search/` directory does not exist. `frontend/src/app/notifications/` directory does not exist.

These are **stale navigation links** — the UI was built for features that were never implemented (or were removed).

### Files
- `frontend/src/components/layout/header.tsx:38-44` — Search link (no page exists)
- `frontend/src/components/layout/header.tsx:47-54` — Notifications link (no page exists)
- `frontend/src/app/` — No `search/` or `notifications/` directories

### Proposed Correction
**Option 1 (quick fix):** Remove the broken links from the header.
```tsx
// Remove lines 37-44 (Search link) and 46-54 (Notifications link)
// Or guard with conditional rendering if the pages will be added later
```

**Option 2 (proper fix):** Create the missing pages:
- `frontend/src/app/search/page.tsx` — Search interface (could use `searchMemory()` from `api.ts`)
- `frontend/src/app/notifications/page.tsx` — Notifications feed (if the feature exists backend-side)

**Recommendation:** Option 1 (remove links) unless the features are planned. The bell icon has a permanent green dot indicator (`bg-emerald-500`) suggesting the feature was intended but never built.

### Verification Procedure
After fix: navigate to `/search` and `/notifications` — should return valid pages, not 404.

---

## Additional Observations

### `NEXT_PUBLIC_API_URL` Critical Dependency
`frontend/src/lib/api.ts:52`:
```typescript
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
```
If this env var is not configured in Vercel, **all API calls fail** because the browser tries to reach `http://localhost:8000` (the user's local machine, not the Render backend). This would manifest as:
- All `fetch()` calls failing with network errors
- App appearing stuck on "Starting GURIQ…" loading screen
- No data loading on dashboard

**Action:** Verify Vercel project environment variables include `NEXT_PUBLIC_API_URL=https://guriq-backend.onrender.com`.

### Double `vary` Header on OPTIONS
The OPTIONS preflight response includes two separate `vary` headers:
```
vary: Origin, Access-Control-Request-Method, Access-Control-Request-Headers, Access-Control-Request-Private-Network
vary: Accept-Encoding
```
This is technically valid HTTP but caused by middleware ordering (CORS middleware runs first, then security headers middleware). Not a bug, but worth noting.

### Auth Cookie SameSite Configuration
`backend/app/config.py:23`:
```python
self.AUTH_COOKIE_SAMESITE = os.getenv("AUTH_COOKIE_SAMESITE", "lax").lower()
```
With `lax` samesite, the refresh cookie is only sent on top-level navigations. If the frontend makes cross-site requests (e.g., from a different subdomain), the cookie won't be included, breaking the refresh flow. Since `AUTH_COOKIE_SECURE=true` is set, changing to `sameSite=none` would enable cross-site cookie sending (required for embeds/iframes, but fine for standard SPA + API split).

---

## Priority Summary

| Priority | Issue | Action |
|----------|-------|--------|
| **P0 (Critical)** | `/search` & `/notifications` 404 | Remove stale links or implement pages |
| **P1 (High)** | Verify `NEXT_PUBLIC_API_URL` in Vercel | Check env vars; if missing, all API calls fail |
| **P2 (Medium)** | Auth 401 flow fragility | Consider `SameSite=none` for cross-origin; add refresh failure logging |
| **P3 (Low)** | CORS reported blocked | Verified working; monitor for recurrence on preview deploys |
| **P3 (Low)** | Roadmap 404 not reproducible | Likely transient; verify frontend error handling |

---

## Files Modified During Investigation
None. This was a read-only investigation. All uncommitted changes preserved.

## Verification Commands Used
```bash
# CORS preflight
curl -X OPTIONS https://guriq-backend.onrender.com/api/v1/ai/chat \
  -H "Origin: https://guriq-frontend.vercel.app" \
  -H "Access-Control-Request-Method: POST"

# Auth endpoints
curl -s -i https://guriq-backend.onrender.com/api/v1/roadmap
curl -s -i https://guriq-backend.onrender.com/api/v1/users/me
curl -s -i https://guriq-backend.onrender.com/api/v1/health

# Frontend 404s
curl -s -i https://guriq-frontend.vercel.app/search
curl -s -i https://guriq-frontend.vercel.app/notifications

# OpenAPI spec (route inventory)
curl -s https://guriq-backend.onrender.com/openapi.json
```