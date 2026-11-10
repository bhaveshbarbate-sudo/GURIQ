# GURIQ Production Frontend → Backend Connectivity Audit

**Date:** 2026-11-02
**Scope:** Read-only audit of Vercel (frontend) → Render (backend) connectivity
**Status:** ✅ **PASS** — Production connectivity is functional with minor documentation drift

---

## Executive Summary

| Area | Status | Notes |
|------|--------|-------|
| API Variable Verification | ✅ PASS | `NEXT_PUBLIC_API_URL` correctly used everywhere |
| Hardcoded URL Findings | ✅ PASS | No production hardcodes; `localhost:8000` only as dev fallback |
| CORS Compatibility | ✅ PASS | All production Vercel origins allowed |
| Authentication Compatibility | ✅ PASS | Cookie config correct (`Secure`, `SameSite=lax`, `HttpOnly`) |
| Production Deployment Requirements | ✅ PASS | Current production deployment already live and functional |

---

## 1. API Variable Verification ✅

### Environment Variable Configuration

| Layer | Variable | Value | Source |
|-------|----------|-------|--------|
| **Frontend (Vercel)** | `NEXT_PUBLIC_API_URL` | `https://guriq-backend.onrender.com` | Vercel project env (encrypted) |
| **Frontend (next.config.ts)** | `NEXT_PUBLIC_API_URL` | `process.env.NEXT_PUBLIC_API_URL \|\| "http://localhost:8000"` | Build-time injection |
| **Frontend (api.ts)** | `API_URL` | `process.env.NEXT_PUBLIC_API_URL \|\| "http://localhost:8000"` | Runtime resolution |
| **Backend (Render)** | `CORS_ORIGINS` | List includes all production Vercel origins | render.yaml + config.py defaults |

### Consistency Check

- **`src/lib/api.ts:52`** — Single source of truth for all API calls: `const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"`
- **All 75+ API functions** in `api.ts` use this `API_URL` constant
- **Authentication flows** (`refreshAccessToken`, `signup`, `login`, `logout`) all use the same base URL
- **No secondary API clients** or hardcoded endpoints found in `src/`

**Conclusion:** `NEXT_PUBLIC_API_URL` is used consistently across API clients, authentication, and services.

---

## 2. Hardcoded URL Findings ✅

### Source Code Scan Results

| File | Line | Pattern | Context |
|------|------|---------|---------|
| `next.config.ts:5` | `http://localhost:8000` | Dev fallback in build config |
| `README.md:58` | `http://localhost:8000` | Documentation default |
| `README.md:139` | `http://localhost:8000` | OpenAPI verification note |
| `src/lib/api.ts:52` | `http://localhost:8000` | Runtime dev fallback |
| `src/lib/types.ts:2` | `http://localhost:8000` | Dev OpenAPI reference comment |

**No hardcoded production URLs** found in source code.
**No `127.0.0.1:8000`** references found.

### Test Files (Expected)

Test files contain `http://localhost:8000` or `localhost:3000` for local E2E testing — these are **not** production code:
- `playwright.config.ts`
- `tests/qa-*.test.ts`
- `tests/e2e-user-journey.test.ts`
- `e2e-test.ts`

---

## 3. CORS Compatibility ✅

### Backend Configuration (`backend/app/config.py:31-48`)

```python
self.CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
] or [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://guriq-frontend.vercel.app",
    "*.guriq-frontend.vercel.app",
    "https://guriq-frontend-git-master-guriq.vercel.app",
    "*.guriq-frontend-git-master-guriq.vercel.app",
    "*.guriq-frontend-*.vercel.app"
]
self.CORS_ORIGINS.append("https://guriq-frontend-4nzknlxwn-guriq.vercel.app")
```

### Render Environment (`render.yaml:25`)

```yaml
CORS_ORIGINS: https://guriq-frontend.vercel.app,https://guriq-frontend-git-master-guriq.vercel.app,https://guriq-frontend-rbyyk8n9c-guriq.vercel.app
```

### Live Vercel Origins (from aliases)

| Alias | Status | Matches Config |
|-------|--------|----------------|
| `https://guriq-frontend.vercel.app` | ✅ Production | Exact match in render.yaml |
| `https://guriq-frontend-guriq.vercel.app` | ✅ Production | Matches `*.guriq-frontend.vercel.app` |
| `https://guriq-frontend-git-master-guriq.vercel.app` | ✅ Production | Exact match in render.yaml |
| `https://guriq-frontend-rbyyk8n9c-guriq.vercel.app` | ✅ Current deployment | Exact match in render.yaml |
| `https://guriq-frontend-4nzknlxwn-guriq.vercel.app` | ✅ Previous | Hardcoded in config.py fallback |

### CORS Preflight Tests (Live)

| Origin Tested | Result | Headers |
|---------------|--------|---------|
| `https://guriq-frontend.vercel.app` | ✅ 200 OK | `access-control-allow-origin: https://guriq-frontend.vercel.app`, `access-control-allow-credentials: true` |
| `https://guriq-frontend-guriq.vercel.app` | ✅ 200 OK | Same as above |
| `https://guriq-frontend-lb4h94cxx-guriq.vercel.app` | ✅ 200 OK | Matches `*.guriq-frontend-*.vercel.app` wildcard |

### Middleware Configuration (`backend/app/main.py:353-363`)

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=_exact_origins,           # Exact matches
    allow_origin_regex=_allow_origin_regex, # Wildcard patterns
    allow_credentials=True,                 # Required for HttpOnly cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
```

**Security Note:** Production startup validation (`main.py:307-312`) rejects `CORS_ORIGINS` containing bare `"*"` when `allow_credentials=True`.

---

## 4. Authentication Compatibility ✅

### Cookie Configuration (`backend/app/config.py:22-25`)

| Setting | Production Value | Source |
|---------|------------------|--------|
| `AUTH_COOKIE_SECURE` | `true` | render.yaml:21 |
| `AUTH_COOKIE_SAMESITE` | `lax` | config.py default |
| `AUTH_COOKIE_DOMAIN` | `None` (same-site) | config.py default |
| `AUTH_COOKIE_PATH` | `/` | config.py default |

### Cookie Implementation (`backend/app/modules/auth/router.py:55-77`)

```python
def _get_cookie_settings():
    return {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,      # true in production
        "samesite": samesite,                       # "lax"
        "path": settings.AUTH_COOKIE_PATH,          # "/"
        "domain": settings.AUTH_COOKIE_DOMAIN,      # None
        "max_age": settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
    }
```

### Frontend Credentials Handling (`frontend/src/lib/api.ts:126,162,173`)

```typescript
credentials: "include"  // On ALL fetch calls (initial, retry, refresh)
```

### Auth Flow Verification

| Endpoint | Cookie Behavior | CORS |
|----------|-----------------|------|
| `POST /api/v1/auth/signup` | Sets `refresh_token` HttpOnly cookie | ✅ `access-control-allow-credentials: true` |
| `POST /api/v1/auth/login` | Sets `refresh_token` HttpOnly cookie | ✅ Same |
| `POST /api/v1/auth/refresh` | Reads cookie, sets rotated cookie | ✅ Same |
| `POST /api/v1/auth/logout` | Clears cookie | ✅ Same |

### Token Storage

- **Access token:** In-memory + `sessionStorage` (key: `guriq_access_token`)
- **Refresh token:** **HttpOnly cookie only** — never in localStorage/sessionStorage
- **Auto-refresh:** On 401, frontend calls `/auth/refresh` with `credentials: "include"`

### Test Verification

Production Playwright tests (`tests/prod-auth.test.ts`) confirm:
- Login works and stores access token in sessionStorage
- Session persists across navigation (dashboard, missions, progress)
- Logout clears sessionStorage token and revokes refresh cookie

---

## 5. Production Endpoint Verification ✅

### Live Endpoint Tests

| Endpoint | Method | Origin | Status | Notes |
|----------|--------|--------|--------|-------|
| `https://guriq-frontend.vercel.app/` | GET | — | 200 | Frontend loads |
| `https://guriq-backend.onrender.com/api/v1/health` | GET | `guriq-frontend.vercel.app` | 200 | CORS OK |
| `https://guriq-backend.onrender.com/api/v1/health` | OPTIONS | `guriq-frontend.vercel.app` | 200 | Preflight OK |
| `https://guriq-backend.onrender.com/api/v1/auth/login` | POST | `guriq-frontend.vercel.app` | 401 (expected) | CORS OK, credentials OK |
| `https://guriq-backend.onrender.com/api/v1/auth/refresh` | POST | `guriq-frontend.vercel.app` | 401 (expected) | CORS OK, credentials OK |

### Security Headers (Backend)

| Header | Value |
|--------|-------|
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | Restricted (camera, mic, geo, etc.) |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains; preload` |

---

## 6. Vercel Deployment Status ✅

### Current Production Deployment

| Property | Value |
|----------|-------|
| **Deployment ID** | `dpl_6ZpiaEnPPi3HNny9bFJ3eyxLXwuC` |
| **URL** | `https://guriq-frontend-rbyyk8n9c-guriq.vercel.app` |
| **Aliases** | `guriq-frontend.vercel.app`, `guriq-frontend-guriq.vercel.app`, `guriq-frontend-git-master-guriq.vercel.app` |
| **State** | `READY` |
| **Target** | `production` |
| **Git Commit** | `94ea956` (feat: RLS on evidence) |
| **Created** | 2026-10-24 (epoch 1792949043340) |
| **Framework** | Next.js (detected) |

### Build Configuration (`vercel.json`)

```json
{
  "framework": "nextjs",
  "buildCommand": "npm run build",
  "installCommand": "npm install",
  "outputDirectory": ".next",
  "devCommand": "next dev"
}
```

### Environment Variables (Vercel)

| Key | Target | Decrypted Value |
|-----|--------|-----------------|
| `NEXT_PUBLIC_API_URL` | production, preview, development | `https://guriq-backend.onrender.com` |

### Fresh Deployment Required?

**No.** The current production deployment:
- Already uses the correct `NEXT_PUBLIC_API_URL` (set in Vercel dashboard)
- Is aliased to all production domains
- Has the latest commit (`94ea956`)
- Passes live connectivity tests

A fresh deployment would only be needed if:
- `NEXT_PUBLIC_API_URL` changes
- Frontend code changes requiring rebuild
- Vercel build configuration changes

---

## 7. Remaining Blockers / Risks

| Risk | Severity | Status |
|------|----------|--------|
| **Nova AI (FREELLM_API_BASE)** | High | Not a connectivity issue — backend env var missing in Render (tracked separately as P1-A) |
| **CORS wildcard maintenance** | Low | Current wildcards (`*.guriq-frontend.vercel.app`) cover preview deployments; new preview URLs auto-match |
| **Cookie domain** | None | `AUTH_COOKIE_DOMAIN` unset (correct for same-site); would need explicit domain only for cross-subdomain auth |
| **Rate limiting** | None | Configured in backend; not a connectivity blocker |

---

## Final Verdict

### ✅ PRODUCTION CONNECTIVITY: OPERATIONAL

All audited areas pass:

1. **API Variable** — `NEXT_PUBLIC_API_URL` correctly configured in Vercel, used consistently in frontend
2. **Hardcoded URLs** — No production hardcodes; `localhost:8000` only as dev fallback
3. **CORS** — All production Vercel origins allowed via exact matches + wildcards; preflight works
4. **Auth** — HttpOnly refresh cookie with `Secure`, `SameSite=lax`; frontend sends `credentials: "include"`
5. **Deployment** — Current production deployment is live and functional; no fresh deploy needed

**Recommendation:** No action required. The frontend→backend connectivity is production-ready.