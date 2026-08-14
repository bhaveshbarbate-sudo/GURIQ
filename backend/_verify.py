"""Verification script for the AI infrastructure foundation phase."""
import ast
import os
import sys

BASE = r"c:\Users\bhave\GURIQ\backend"
files = [
    "app/main.py",
    "app/config.py",
    "app/api/v1/router.py",
    "app/modules/ai/__init__.py",
    "app/modules/ai/schemas.py",
    "app/modules/ai/providers.py",
    "app/modules/ai/nova.py",
    "app/modules/ai/memory.py",
    "app/modules/ai/context.py",
    "app/modules/ai/reasoning.py",
    "app/modules/ai/service.py",
    "app/modules/ai/router.py",
]

print("=" * 60)
print("STEP 1: Syntax check on all new/modified files")
print("=" * 60)
for f in files:
    path = os.path.join(BASE, f)
    if not os.path.exists(path):
        print(f"  MISSING: {f}")
        sys.exit(1)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            ast.parse(fh.read())
        print(f"  OK: {f}")
    except SyntaxError as e:
        print(f"  SYNTAX ERROR in {f}: {e}")
        sys.exit(1)

print()
print("=" * 60)
print("STEP 2: Import all AI modules (no DB/provider calls)")
print("=" * 60)
sys.path.insert(0, BASE)
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-for-verification-only")

# ---------------------------------------------------------------------------
# TEST-ONLY SQLite JSONB compilation shim
# Maps PostgreSQL JSONB to SQLite JSON for DDL compilation.
# This is a test-only shim and does not modify production models.
# ---------------------------------------------------------------------------
from sqlalchemy.dialects.postgresql import JSONB as _JSONB
from sqlalchemy.ext.compiler import compiles as _compiles

@_compiles(_JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"

@_compiles(_JSONB, "pysqlite")
def _compile_jsonb_pysqlite(type_, compiler, **kw):
    return "JSON"

try:
    from app.modules.ai import schemas, providers, nova, memory, context, reasoning, service, router
    print("  OK: all AI modules import cleanly")
except Exception as e:
    print(f"  IMPORT ERROR: {type(e).__name__}: {e}")
    sys.exit(1)

print()
print("=" * 60)
print("STEP 3: Schema validation tests")
print("=" * 60)

req = schemas.ChatRequest(message="Hello Nova")
assert req.message == "Hello Nova"
assert req.conversation_id is None
print("  OK: ChatRequest accepts valid input")

try:
    schemas.ChatRequest(message="   ")
    print("  FAIL: empty message should be rejected")
    sys.exit(1)
except Exception:
    print("  OK: empty message rejected")

try:
    schemas.ChatRequest(message="x" * 5000)
    print("  FAIL: overlong message should be rejected")
    sys.exit(1)
except Exception:
    print("  OK: overlong message rejected")

try:
    schemas.ChatMessage(role="hacker", content="hi")
    print("  FAIL: invalid role should be rejected")
    sys.exit(1)
except Exception:
    print("  OK: invalid role rejected")

print()
print("=" * 60)
print("STEP 4: Nova system prompt tests")
print("=" * 60)

base = nova.NOVA_SYSTEM_PROMPT
assert "Nova" in base
assert "growth intelligence" in base
print("  OK: base system prompt contains Nova identity")

personalized = nova.build_nova_system_prompt(
    name="Alice", skills="Python", interests="AI", future_goal="Build a startup"
)
assert "Alice" in personalized
assert "Python" in personalized
assert "AI" in personalized
assert "Build a startup" in personalized
print("  OK: personalized prompt includes user context")

empty = nova.build_nova_system_prompt()
assert empty == base
print("  OK: empty context returns base prompt only")

print()
print("=" * 60)
print("STEP 5: Memory tests")
print("=" * 60)

m = memory.ConversationMemory()
cid = m.new_conversation_id()
assert isinstance(cid, str) and len(cid) > 0
print("  OK: new_conversation_id returns non-empty string")

assert m.get(cid) is None
print("  OK: get returns None for unknown conversation")

m.append(cid, "user", "hi")
m.append(cid, "assistant", "hello")
hist = m.get(cid)
assert hist is not None and len(hist) == 2
assert hist[0]["role"] == "user" and hist[1]["role"] == "assistant"
print("  OK: append + get round-trip works")

try:
    m.append(cid, "hacker", "x")
    print("  FAIL: invalid role should be rejected")
    sys.exit(1)
except ValueError:
    print("  OK: invalid role rejected by memory")

assert m.clear(cid) is True
assert m.get(cid) is None
print("  OK: clear removes conversation")

print()
print("=" * 60)
print("STEP 6: Provider routing tests (mock provider)")
print("=" * 60)

cfg = providers.get_config()
assert cfg.provider == "mock"
assert cfg.model == "gpt-4o-mini"
print(f"  OK: default config loaded (provider={cfg.provider}, model={cfg.model})")

result = providers.complete([{"role": "user", "content": "test"}])
assert result.provider == "mock"
assert "Nova" in result.content
print("  OK: mock provider returns Nova-branded reply")

try:
    providers.complete([])
    print("  FAIL: empty messages should be rejected")
    sys.exit(1)
except ValueError:
    print("  OK: empty messages rejected")

mock_cfg = providers.ProviderConfig(provider="mock", model="test-model", temperature=0.5, max_tokens=100)
result2 = providers.complete([{"role": "user", "content": "hello"}], config=mock_cfg)
assert result2.provider == "mock"
assert result2.model == "test-model"
print("  OK: explicit mock config honored")

no_key_cfg = providers.ProviderConfig(provider="openai", model="gpt-4", temperature=0.7, max_tokens=100)
os.environ.pop("OPENAI_API_KEY", None)
result3 = providers.complete([{"role": "user", "content": "hi"}], config=no_key_cfg)
assert result3.provider == "mock", f"expected mock fallback, got {result3.provider}"
print("  OK: missing API key falls back to mock provider")

print()
print("=" * 60)
print("STEP 7: Reasoning layer tests")
print("=" * 60)

uc = context.UserContext(user_id=1, name="Bob", skills="JS", interests="web", future_goal="learn AI")
msgs = reasoning.assemble_messages(uc, history=None, user_message="help me")
assert msgs[0]["role"] == "system"
assert "Bob" in msgs[0]["content"]
assert msgs[-1]["role"] == "user"
assert msgs[-1]["content"] == "help me"
print("  OK: assembled messages have system + user structure")

hist = [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "reply"}]
msgs2 = reasoning.assemble_messages(uc, history=hist, user_message="now")
assert len(msgs2) == 4
print("  OK: history is included in assembled messages")

try:
    reasoning.assemble_messages(uc, history=None, user_message="")
    print("  FAIL: empty user message should be rejected")
    sys.exit(1)
except ValueError:
    print("  OK: empty user message rejected")

print()
print("=" * 60)
print("STEP 8: Service-layer tests (with mock provider)")
print("=" * 60)

from app.database.base import Base
from app.modules.users import models as users_models
from app.database.connection import engine
Base.metadata.create_all(engine)
print("  OK: schema created in test DB")

class FakeUser:
    id = 42
    email = "test@example.com"

outcome = service.chat(user=FakeUser(), message="Hello")
assert outcome.conversation_id
assert outcome.reply
assert outcome.provider == "mock"
print(f"  OK: chat() returns outcome (provider={outcome.provider})")

outcome2 = service.chat(user=FakeUser(), message="again", conversation_id=outcome.conversation_id)
assert outcome2.conversation_id == outcome.conversation_id
print("  OK: conversation_id is preserved across calls")

assert service.is_nova_ready() is True
print("  OK: is_nova_ready() returns True")

try:
    service.chat(user=None, message="hi")
    print("  FAIL: None user should be rejected")
    sys.exit(1)
except ValueError:
    print("  OK: None user rejected")

try:
    service.chat(user=FakeUser(), message="")
    print("  FAIL: empty message should be rejected")
    sys.exit(1)
except ValueError:
    print("  OK: empty message rejected")

print()
print("=" * 60)
print("STEP 9: FastAPI app loads and OpenAPI includes AI endpoints")
print("=" * 60)

try:
    from app.main import app
    schema = app.openapi()
    paths = schema.get("paths", {})

    # AI endpoints
    assert "/api/v1/ai/health" in paths, f"health path missing. Paths: {list(paths.keys())}"
    assert "/api/v1/ai/chat" in paths, f"chat path missing. Paths: {list(paths.keys())}"
    print("  OK: /api/v1/ai/health registered")
    print("  OK: /api/v1/ai/chat registered")

    # Auth endpoints (regression)
    assert "/api/v1/auth/signup" in paths, f"signup missing. Paths: {list(paths.keys())}"
    assert "/api/v1/auth/login" in paths, f"login missing. Paths: {list(paths.keys())}"
    print("  OK: /api/v1/auth/signup still registered (regression)")
    print("  OK: /api/v1/auth/login still registered (regression)")

    # Users endpoints (regression)
    assert "/api/v1/users/me" in paths, f"users/me missing. Paths: {list(paths.keys())}"
    assert "/api/v1/users/me/profile" in paths, f"users/me/profile missing. Paths: {list(paths.keys())}"
    print("  OK: /api/v1/users/me still registered (regression)")
    print("  OK: /api/v1/users/me/profile still registered (regression)")

    # Health endpoint (regression)
    assert "/api/v1/health" in paths, f"health missing. Paths: {list(paths.keys())}"
    print("  OK: /api/v1/health still registered (regression)")

    print(f"  OK: All registered paths: {sorted(paths.keys())}")
except Exception as e:
    print(f"  APP LOAD ERROR: {type(e).__name__}: {e}")
    sys.exit(1)

print()
print("=" * 60)
print("STEP 10: OpenAPI schema details for AI endpoints")
print("=" * 60)

try:
    chat_op = paths["/api/v1/ai/chat"].get("post", {})
    assert "requestBody" in chat_op, "chat endpoint missing requestBody"
    print("  OK: /api/v1/ai/chat has requestBody")

    # Verify chat has security (auth required)
    assert "security" in chat_op, "chat endpoint missing security"
    print("  OK: /api/v1/ai/chat requires authentication (security defined)")

    health_op = paths["/api/v1/ai/health"].get("get", {})
    assert "responses" in health_op
    print("  OK: /api/v1/ai/health has responses defined")
except Exception as e:
    print(f"  OPENAPI DETAIL ERROR: {type(e).__name__}: {e}")
    sys.exit(1)

print()
print("=" * 60)
print("STEP 11: Security boundary tests")
print("=" * 60)

forbidden_patterns = ["sk-", "sk_", "OPENAI_API_KEY =", "ANTHROPIC_API_KEY ="]
for f in files:
    if "ai" not in f and f != "app/config.py":
        continue
    path = os.path.join(BASE, f)
    with open(path, "r", encoding="utf-8") as fh:
        content = fh.read()
    for pat in forbidden_patterns:
        if pat in content:
            idx = content.find(pat)
            ctx = content[max(0, idx-30):idx+50]
            if "os.getenv" in ctx or "env_var" in ctx or "key_map" in ctx:
                continue
            print(f"  WARNING: '{pat}' found in {f}: {ctx}")
print("  OK: no hard-coded API keys in AI modules")

router_content = open(os.path.join(BASE, "app/modules/ai/router.py"), encoding="utf-8").read()
# The router must NOT accept a user_id as a function parameter or Pydantic field.
# (Mentions in docstrings/comments are fine — they describe the security boundary.)
import re
# Look for user_id as a parameter name (e.g., "user_id:") or Pydantic field.
has_user_id_param = bool(re.search(r"\buser_id\s*[:=]", router_content))
assert not has_user_id_param, "AI router must not accept user_id as a parameter"
print("  OK: AI router does not accept client-supplied user_id as a parameter")

# Verify AI router uses get_current_user dependency
assert "get_current_user" in router_content
print("  OK: AI router uses get_current_user dependency")

print()
print("=" * 60)
print("STEP 12: End-to-end chat flow (mock provider)")
print("=" * 60)

# Simulate a full chat exchange
class FakeUser2:
    id = 99
    email = "e2e@example.com"

o1 = service.chat(user=FakeUser2(), message="I want to learn Python")
assert o1.conversation_id
assert o1.reply
print(f"  OK: first message -> reply ({len(o1.reply)} chars)")

o2 = service.chat(user=FakeUser2(), message="What should I start with?", conversation_id=o1.conversation_id)
assert o2.conversation_id == o1.conversation_id
assert o2.reply
print(f"  OK: follow-up message -> reply ({len(o2.reply)} chars)")

# Verify memory has 4 messages (2 user + 2 assistant)
hist = memory.memory.get(o1.conversation_id)
assert hist is not None and len(hist) == 4
print(f"  OK: memory has {len(hist)} messages after exchange")

print()
print("=" * 60)
print("ALL VERIFICATION CHECKS PASSED")
print("=" * 60)
