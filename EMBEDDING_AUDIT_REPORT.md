# Embedding/AI Pipeline Audit Report

**Date**: 2026-08-25
**Scope**: Read-only investigation of embedding generation, AI provider abstraction, configuration, mock behavior, failure handling, and provider/API boundaries.

---

## 1. Embedding Generation Implementation (`backend/app/modules/ai/embedding.py`)

### Core Design
- Provides **deterministic mock embeddings** (SHA-256 based) and **real provider embeddings** via LiteLLM
- Mock mode has **no network calls** - purely deterministic hash-based vectors
- Real mode uses LiteLLM's embeddings API with configured `EMBEDDING_MODEL`

### Mock Embedding (`_mock_embedding`)
- Hashes input text via SHA-256 of UTF-8 encoded bytes
- Converts bytes to floats in `[0, 1)` by dividing by 255
- Maps to `[-1, 1]` range for better distribution
- Repeats/truncates pattern to reach exact requested dimension
- **Normalizes to unit length** (cosine similarity works)
- Guarantees: same input → same output, no NaN/inf, normalized, stable across runs/processes

### Real Provider Embedding (`_real_embedding`)
- Uses LiteLLM's `litellm.embeddings()` endpoint
- Normalizes model format (e.g., adds `groq/` prefix for Groq provider)
- Validates that returned dimension matches expected dimension
- Translates LiteLLM errors to project's `ProviderError` subclasses
- Falls back to mock if LiteLLM not installed

### Public API
- `embed(text, config, dimension)` - main entry point
- `get_config()` - returns current `ProviderConfig`
- `DEFAULT_EMBEDDING_MODEL = "openai/text-embedding-ada-002"`
- `DEFAULT_EMBEDDING_DIMENSION` from `Settings.EMBEDDING_DIMENSION` (default 1536)

### Dimension Validation
- Must be positive and ≤ 8192
- `embed()` validates and raises `ProviderConfigError` if invalid

### Key Design Decisions
1. **Mock-or-real switch**: `cfg.provider == "mock"` OR `not _has_provider_key(cfg.provider)` → use mock
2. **Dimension parameter**: Can be overridden explicitly, otherwise falls back to `Settings.EMBEDDING_DIMENSION`
3. **Deterministic**: SHA-256 ensures reproducibility across runs/processes
4. **Unit-normalized**: Enables cosine similarity for semantic search

---

## 2. AI Provider Abstraction (`backend/app/modules/ai/providers.py`)

### Error Type Hierarchy
```
ProviderError (base)
  → ProviderConfigError (misconfigured)
  → ProviderAuthError (bad credentials)
  → ProviderRateLimitError (rate limited)
  → ProviderTimeoutError (timed out)
  → ProviderUnavailableError (unreachable/5xx)
  → ProviderResponseError (malformed response)
```

### Configuration Loading (`_load_config`)
- Reads from environment: `AI_PROVIDER`, `AI_MODEL`, `AI_TEMPERATURE`, `AI_MAX_TOKENS`, `AI_TIMEOUT_SECONDS`
- Safe defaults: provider="mock", model="gpt-4o-mini", temperature=0.7, max_tokens=1000, timeout=30s
- Clamps values to sensible ranges (temperature [0,2], max_tokens [1,8000], timeout [5,120])

### Provider Key Checking (`_has_provider_key`)
- Maps provider names to environment variable names:
  - openai → OPENAI_API_KEY
  - anthropic → ANTHROPIC_API_KEY
  - google → GOOGLE_API_KEY
  - cohere → COHERE_API_KEY
  - mistral → MISTRAL_API_KEY
  - groq → GROQ_API_KEY
  - azure → AZURE_API_KEY
- Returns True only if env var is set AND non-empty

### Routing Logic (`complete`)
1. If `config.provider == "mock"` → use mock provider
2. If no API key configured for requested provider → fall back to mock
3. Otherwise → attempt real LiteLLM call

### Mock Provider (`_mock_complete`)
- Deterministic placeholder responses
- **Roadmap generation**: returns valid fenced JSON block
- **Mission generation**: returns valid fenced JSON block
- **General**: echoes user input with prefix

### LiteLLM Integration (`_litellm_complete`)
- Lazy-imports LiteLLM (module is optional)
- Normalizes model identifier (adds provider prefix for Groq)
- Calls `litellm.completion()` with messages, temperature, max_tokens, timeout
- Classifies errors into specific `ProviderError` subclasses
- Never logs API keys or full prompts

### Verification (`verify_real_provider`)
- Makes minimal 1-token probe call to verify connectivity
- Raises `ProviderConfigError` if provider is mock or credentials missing
- Sends system prompt + "ping" user message, expects "OK" response

### Public API
- `complete(messages, config)` - route completion request
- `get_config()` - return current provider config
- `get_mode()` - returns "mock" or "real"
- `verify_real_provider(config)` - test connectivity

---

## 3. Configuration for Embeddings (`backend/app/config.py`)

### Embedding Settings
- `AI_PROVIDER`: str = `os.getenv("AI_PROVIDER", "mock")` — defaults to "mock"
- `AI_MODEL`: str = `os.getenv("AI_MODEL", "gpt-4o-mini")`
- `AI_TEMPERATURE`: float = `os.getenv("AI_TEMPERATURE", "0.7")`
- `AI_MAX_TOKENS`: int = `os.getenv("AI_MAX_TOKENS", "1000")`
- `EMBEDDING_DIMENSION`: int = `os.getenv("EMBEDDING_DIMENSION", "1536")` — separate from token count
- `AI_TIMEOUT_SECONDS`: int = clamped to [5, 120], default 30

### Key Points
- **Provider keys (OPENAI_API_KEY, etc.) are NOT stored on Settings** — read directly by LiteLLM from environment
- `EMBEDDING_DIMENSION` is explicitly separate from `AI_MAX_TOKENS` (token count vs vector dimension)
- All settings have safe development defaults, but are **rejected at startup** if `DEBUG=False` and required fields missing (checked in `main.py`)

### Environment Variables
- `.env` loaded from backend directory (parent of `app/`)
- Common vars: `AI_PROVIDER`, `AI_MODEL`, `AI_TEMPERATURE`, `AI_MAX_TOKENS`, `EMBEDDING_DIMENSION`, `AI_TIMEOUT_SECONDS`

---

## 4. Mock/Test Behavior (How Tests Avoid Real Provider Calls)

### Test Configuration
All AI-related tests set environment before importing:
```python
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_*.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"
```

### Test Files Evidence
- `tests/test_embedding.py` — Forces `AI_PROVIDER=mock`, tests mock embedding determinism, dimension handling, normalization, range, NaN/inf absence, unicode support
- `tests/test_nova_e2e.py` — Auto-uses `force_mock_provider` fixture, sets `AI_PROVIDER=mock` via `monkeypatch`
- Tests use **in-memory SQLite** databases (temporary `.db` files)
- `test_embedding.py` specifically validates:
  - Determinism: same input → same output
  - Different inputs → different outputs
  - Correct dimension (1536, 384, 768)
  - Unit normalization (||v|| ≈ 1.0)
  - No NaN/inf values
  - Range [-1, 1]
  - Empty string and unicode handling

### Provider Fallback Chain
1. `embed()` checks `cfg.provider == "mock"` → mock
2. `embed()` checks `not _has_provider_key(cfg.provider)` → mock (no API key)
3. Only if provider is set AND key exists → real LiteLLM call
4. LiteLLM not installed → fall back to mock (`ImportError` in `_real_embedding`)

---

## 5. Failure Handling and Error Paths

### Embedding Failures
- `embed()` validates dimension (0 or >8192 → `ProviderConfigError`)
- LiteLLM not installed → falls back to mock (`_real_embedding` catches `ImportError`)
- LiteLLM call fails → `ProviderError` with message "Embedding call failed: {exc}"
- Dimension mismatch (provider returns wrong dim) → `ProviderConfigError`

### Provider Call Failures (LiteLLM)
- `_classify_litellm_error()` translates raw exceptions to project abstractions:
  - Auth errors → `ProviderAuthError`
  - Rate limiting → `ProviderRateLimitError`
  - Timeout → `ProviderTimeoutError`
  - Not found/invalid model → `ProviderConfigError`
  - Connection/unavailable → `ProviderUnavailableError`
  - Default → generic `ProviderError`
- Never includes original message (may contain prompts/keys) in returned error

### AI Service Failures (`backend/app/modules/ai/service.py`)
- `chat()` catches `ProviderError` → raises `AIServiceError`
- `AIServiceError` → router returns 503 "AI service is temporarily unavailable"
- Onboarding signal extraction and intelligence are **fully defensive** — any error is caught and logged, chat flow always succeeds
- Database write failures are caught and logged, do not break response

### Verification Endpoint Failures (`backend/app/modules/ai/router.py` - `ai_verify`)
- Mock mode or missing credentials → returns `status="error", error="not_configured"`
- `ProviderConfigError` → `status="error", error="not_configured"`
- `ProviderAuthError` → `status="error", error="auth_failed"`
- `ProviderRateLimitError` → `status="error", error="rate_limited"`
- `ProviderTimeoutError` → `status="error", error="timeout"`
- `ProviderUnavailableError` → `status="error", error="unavailable"`
- `ProviderResponseError` → `status="error", error="malformed_response"`
- Generic `ProviderError` → `status="error", error="provider_error"`
- Catch-all `Exception` → `status="error", error="internal_error"` (logged, no internals leaked)

### Safety Guarantees
- **Never leak raw_ai_output** in evaluation responses
- **Never leak error_message** in evaluation responses  
- **Never leak API keys** or full prompts
- **Never leak stack traces** or provider internals to clients
- All error responses use generic, client-safe messages

---

## 6. Provider/API Boundary

### Boundary Structure
```
Client → FastAPI Router (ai/router.py) → AI Service (ai/service.py) → Provider (ai/providers.py) → LiteLLM / Mock
                                   ↑                                    |
                                   └── Database (SQLite/PostgreSQL) ◄─────┘
```

### What Crosses the Boundary (outgoing)
From router → service:
- `ChatRequest` (user message, optional conversation_id)
- User object (authenticated)

From service → providers:
- `List[dict]` (message history)
- `ProviderConfig` (provider/model/temperature/max_tokens/timeout)

From providers → service:
- `ProviderResult` (content, provider, model) — **only safe, redacted content**
- Specific `ProviderError` subclass (never raw exception details)

### What Crosses the Boundary (incoming)
From service → router:
- `ChatOutcome` (conversation_id, reply, provider, model)

From router → client:
- `AIHealthResponse` (status, mode, provider, model, credentials_configured, nova_ready)
- `ChatResponse` (conversation_id, reply, provider, model)
- `AIVerifyResponse` (status, mode, provider, model, reply, error)
- `MemorySearchResponse` (items with safe fields only, count, query, etc.)

### Boundary Enforcement
1. **No client-supplied user_id** — always derived from authenticated JWT
2. **Ownership gates** — conversations scoped to authenticated user only
3. **Response sanitization** — embeddings, metadata_json, raw AI output never in API responses
4. **Error sanitization** — no raw exception messages, no API keys, no stack traces
5. **Configuration separation** — provider keys read from env by LiteLLM, never stored in app code
6. **Mock-first design** — safe defaults when no credentials configured

### API Endpoints and Their Boundary Behavior
| Endpoint | Auth | Provider Call | Boundary Behavior |
|---|---|---|---|
| `GET /ai/health` | No | No | Returns mode/config without any provider call or key exposure |
| `POST /ai/chat` | Yes | Yes (via service) | Full provider call, onboarding extraction, persistence |
| `POST /ai/verify` | Yes | Conditional (only if real provider + creds) | Returns status/error without leaking internals |
| `GET /ai/conversations` | Yes | No | DB query only, user-scoped |
| `GET /memory/search` | Yes | Conditional (generates embedding) | Embedding generated mock/real, search results user-scoped |

---

## Summary of Key Design Principles

1. **Mock by default** — `AI_PROVIDER` defaults to `"mock"`, all functions fall back gracefully
2. **Deterministic mocks** — SHA-256 based embeddings, fenced JSON for roadmap/missions
3. **Graceful degradation** — real provider failures fall back to mock, not hard crashes
4. **Defensive error handling** — every provider call wrapped in try/except, errors translated to safe subclasses
5. **No secret leakage** — API keys never stored in code, never logged, never exposed in responses
6. **User isolation** — all DB queries scoped to authenticated user; client can never supply user_id
7. **Unit-normalized embeddings** — enables cosine similarity across mock and real modes
8. **Dimension separation** — `EMBEDDING_DIMENSION` distinct from token count (`AI_MAX_TOKENS`)
9. **Comprehensive test coverage** — all tests force `AI_PROVIDER=mock` with in-memory SQLite
10. **Safety first** — evaluation responses explicitly exclude `raw_ai_output` and `error_message`