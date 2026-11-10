# FreeLLMAPI — Production Authentication Investigation Report
**Date:** 2026-10-13
**Status:** Root Cause Identified — Action Required

---

## Executive Summary

**Root Cause:** GURIQ's Render backend has `AI_PROVIDER=freellmapi` configured but `FREELLM_API_BASE` is **missing** from Render environment variables. The code falls back to `http://localhost:3001/v1` which is unreachable from cloud infrastructure.

**FreeLLMAPI Authentication Model:** Uses a **single unified API key** stored in its SQLite database (`settings` table, key = `unified_api_key`). This key is NOT an environment variable — it's generated on first run and persisted in the database.

**Local vs. Production Mismatch:**
- Local FreeLLMAPI (`localhost:3001`) → unified key exists in local SQLite
- Deployed FreeLLMAPI (`freellmapi-bhavesh.onrender.com`) → uses a **different** unified key stored in its own deployed database
- The local key does NOT work against the deployed instance

---

## Stage 1: Authentication Inspection

### FreeLLMAPI Auth Architecture

```
┌─────────────────────────────────────────────────────────────┐
│ FreeLLMAPI Server                                            │
│                                                              │
│  Dashboard Auth (browser)                                   │
│  └─ Session tokens (JWT-like) stored in sessions table     │
│     Required for: /api/settings/*, /api/keys/*              │
│                                                              │
│  API Auth (service-to-service)                              │
│  └─ Unified API key stored in settings table                │
│     Key format: "freellmapi-<32-char-hex>"                  │
│     Used by: /v1/*, /v1/chat/completions, /v1/models        │
│     Auth header: Authorization: Bearer <unified_api_key>    │
│     Also accepts: x-api-key header                          │
└─────────────────────────────────────────────────────────────┘
```

### Key Endpoints

| Endpoint | Auth Required | Description |
|----------|--------------|-------------|
| `GET /api/settings/api-key` | ✅ Yes | Returns current unified API key |
| `POST /api/settings/api-key/regenerate` | ✅ Yes | Generates new unified API key |
| `GET /v1/models` | ✅ API key | Lists available models |
| `POST /v1/chat/completions` | ✅ API key | Chat completions (OpenAI-compatible) |

### Code References

- **Key storage:** `/server/src/db/index.ts:127-136`
- **Key retrieval:** `getUnifiedApiKey()` function
- **Key generation:** `regenerateUnifiedApiKey()` function
- **Auth check (proxy):** `/server/src/routes/proxy.ts:62-68`
- **Auth check (responses):** `/server/src/routes/responses.ts:315`

### GURIQ Provider Code

- **Key lookup:** `backend/app/modules/ai/providers.py:151` — maps `"freellmapi"` → `"FREELLM_API_KEY"`
- **Base URL:** `backend/app/modules/ai/providers.py:521` — `os.getenv("FREELLM_API_BASE", "http://localhost:3001/v1")`
- **Error handling:** Lines 550-571 — connection errors → `ProviderUnavailableError` → HTTP 503

---

## Stage 2: Authentication Contract

### Supported Mechanism

FreeLLMAPI supports **one authentication method** for API requests:
- **Header:** `Authorization: Bearer <unified_api_key>` OR `x-api-key: <unified_api_key>`
- **Key format:** `freellmapi-<32-char-hex>`
- **Storage:** SQLite `settings` table (key = `unified_api_key`)

### NOT Supported
- Dashboard session tokens for API requests
- Per-user API keys (like OpenAI's organization keys)
- Environment variable-based key configuration (key is database-stored)

---

## Stage 3: Minimal Safe Fix Options

### Option A: Configure FreeLLMAPI with Environment Variable (Recommended)

FreeLLMAPI does NOT currently support `UNIFIED_API_KEY` environment variable. The key is always generated and stored in the database on first run.

**Required changes to FreeLLMAPI:**
1. Add `UNIFIED_API_KEY` environment variable support to `env.ts`
2. Use env var if set, otherwise generate and store in DB (existing behavior)
3. Redeploy FreeLLMAPI with the new code

**Files to modify in FreeLLMAPI:**
- `/server/src/env.ts` — Add `UNIFIED_API_KEY` env var
- `/server/src/db/index.ts` — Modify `getUnifiedApiKey()` to check env first

### Option B: Switch GURIQ to Standard OpenAI-Compatible Provider

Use a provider that natively supports standard API keys (OpenAI, Groq, OpenRouter, etc.).

**Changes required in GURIQ:**
1. Set `AI_PROVIDER=openai` (or `groq`, `openrouter`)
2. Set `OPENAI_API_KEY=<key>` or `GROQ_API_KEY=<key>` in Render env vars
3. Set `AI_MODEL=gpt-4o-mini` (or desired model)

**Pros:**
- No FreeLLMAPI changes needed
- Standard API key authentication
- Better uptime SLAs (commercial providers)

**Cons:**
- Cost per token (FreeLLMAPI is free/self-hosted)
- Requires external API key from provider

### Option C: Add Reverse Proxy with Session Token Conversion

Deploy a lightweight proxy that converts FreeLLMAPI's session tokens to API keys.

**Pros:**
- No changes to either service
**Cons:**
- Additional infrastructure complexity
- Not recommended for beta stage

---

## Stage 4: Verified Connectivity

### Local FreeLLMAPI (Working)
```bash
curl -X POST http://localhost:3001/v1/chat/completions \
  -H "Authorization: Bearer <local-unified-key>" \
  -H "Content-Type: application/json" \
  -d '{"model":"glm-4.5-flash","messages":[{"role":"user","content":"hi"}],"max_tokens":5}'
```
**Result:** ✅ 200 OK — Returns completion

### Deployed FreeLLMAPI (Broken)
```bash
curl -X POST https://freellmapi-bhavesh.onrender.com/v1/chat/completions \
  -H "Authorization: Bearer <local-unified-key>" \
  -H "Content-Type: application/json" \
  -d '{"model":"glm-4.5-flash","messages":[{"role":"user","content":"hi"}],"max_tokens":5}'
```
**Result:** ❌ 401 Unauthorized — "Invalid API key"

### GURIQ Production (Broken)
```bash
curl -X POST https://guriq-backend.onrender.com/api/v1/ai/chat \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"message":"test"}'
```
**Result:** ❌ 500 Internal Server Error — Provider connection failed

---

## Stage 5: Findings & Recommendations

### Authentication Model
FreeLLMAPI uses a **single unified API key** stored in its SQLite database. This key is auto-generated on first run and is NOT configurable via environment variables (without code changes).

### Root Cause of Local-vs-Production Mismatch
The local and deployed FreeLLMAPI instances have **separate SQLite databases** with **different unified API keys**. The local key cannot authenticate against the deployed instance.

### Recommended Fix: Option B (Switch Provider)

**Immediate action:** Configure GURIQ to use a standard OpenAI-compatible provider until FreeLLMAPI is updated to support environment variable-based API keys.

**Render environment variables to set:**
```
AI_PROVIDER=openai
AI_MODEL=gpt-4o-mini
OPENAI_API_KEY=<your-openai-key>
```

**Alternative providers supported by GURIQ:**
- `openai` → `OPENAI_API_KEY`
- `groq` → `GROQ_API_KEY`
- `anthropic` → `ANTHROPIC_API_KEY`
- `mistral` → `MISTRAL_API_KEY`
- `google` → `GOOGLE_API_KEY`

### Longer-term Fix: Update FreeLLMAPI

Add `UNIFIED_API_KEY` environment variable support to FreeLLMAPI:

**Modified `env.ts`:**
```typescript
export const UNIFIED_API_KEY = process.env.UNIFIED_API_KEY ?? '';
```

**Modified `db/index.ts`:**
```typescript
export function getUnifiedApiKey(): string {
  // Use env var if provided, otherwise read from DB
  if (UNIFIED_API_KEY) return UNIFIED_API_KEY;
  const db = getDb();
  const row = db.prepare("SELECT value FROM settings WHERE key = 'unified_api_key'").get() as { value: string };
  return row.value;
}
```

**Then in Render for FreeLLMAPI:**
```
UNIFIED_API_KEY=freellmapi-<your-preferred-key>
```

**Then in Render for GURIQ:**
```
FREELLM_API_BASE=https://freellmapi-bhavesh.onrender.com/v1
FREELLM_API_KEY=freellmapi-<your-preferred-key>
```

---

## Remaining Blockers

1. **FreeLLMAPI lacks env var support** — Must be added to support cloud deployments with predictable API keys
2. **GURIQ render.yaml missing FREELLM_API_BASE** — Currently defaults to localhost
3. **No fallback provider configured** — If FreeLLMAPI is unavailable, GURIQ has no backup

---

## Files Referenced

| File | Purpose |
|------|---------|
| `/server/src/db/index.ts` | Unified API key storage/retrieval |
| `/server/src/routes/proxy.ts` | API key validation in proxy |
| `/server/src/routes/responses.ts` | API key validation in responses |
| `/server/src/routes/settings.ts` | Key management endpoints |
| `/backend/app/modules/ai/providers.py` | GURIQ provider routing |
| `/backend/.env` | Local provider configuration |
| `/backend/.env.example` | Environment variable documentation |

---

Report generated: 2026-10-13
Investigator: Claude Code (Agnes)
Repository: C:\Users\bhave\GURIQ
