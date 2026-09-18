import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the backend directory (parent of app directory)
backend_dir = Path(__file__).parent.parent
load_dotenv(backend_dir / ".env")


class Settings:
    def __init__(self):
        self.DEBUG: bool = os.getenv("DEBUG", "False").lower() in ["true", "1", "t"]
        # Fail closed in production: SECRET_KEY and DATABASE_URL MUST be set
        # explicitly in production. The defaults below are for local development
        # only and are rejected at startup if DEBUG=False (checked in main.py).
        self.DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./guriq.db")
        self.SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")

        # Authentication configuration
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
        self.REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "30"))
        self.AUTH_COOKIE_SECURE: bool = os.getenv("AUTH_COOKIE_SECURE", "False").lower() in ["true", "1", "t"]
        self.AUTH_COOKIE_SAMESITE: str = os.getenv("AUTH_COOKIE_SAMESITE", "lax").lower()
        self.AUTH_COOKIE_DOMAIN: str | None = os.getenv("AUTH_COOKIE_DOMAIN") or None
        self.AUTH_COOKIE_PATH: str = os.getenv("AUTH_COOKIE_PATH", "/")

        # CORS configuration — allows the production frontend origin(s) to make
        # credentialed requests (HttpOnly cookie transport requires CORS).
        # Comma-separated list, e.g. "https://guriq.vercel.app,https://api.guriq.app".
        # When unset, defaults to localhost dev origins only.
        self.CORS_ORIGINS: list[str] = [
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

        # Explicit production Vercel deployment URL (current production build).
        # Kept as an exact origin so the production slug is always allowed
        # even if the wildcard regex is narrowed in the future.
        self.CORS_ORIGINS.append("https://guriq-frontend-4nzknlxwn-guriq.vercel.app")

        # AI / Nova configuration. Provider keys (OPENAI_API_KEY, etc.)
        # are read directly by LiteLLM from the environment and are NOT
        # stored on the Settings object.
        self.AI_PROVIDER: str = os.getenv("AI_PROVIDER", "mock")
        self.AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4o-mini")
        self.AI_TEMPERATURE: float = float(os.getenv("AI_TEMPERATURE", "0.7"))
        self.AI_MAX_TOKENS: int = int(os.getenv("AI_MAX_TOKENS", "1000"))

        # Multi-model routing configuration (benchmark-derived defaults).
        # Each task type resolves to a configured model via get_model_for_task().
        # Falls back to AI_MODEL if no specific override is set.
        self.AI_MODEL_NOVA_CONVERSATION: str = os.getenv("AI_MODEL_NOVA_CONVERSATION", "command-a-reasoning-08-2025")
        self.AI_MODEL_ROADMAP: str = os.getenv("AI_MODEL_ROADMAP", "agnes-2.5-flash")
        self.AI_MODEL_MISSION: str = os.getenv("AI_MODEL_MISSION", "command-a-reasoning-08-2025")
        self.AI_MODEL_REFLECTION: str = os.getenv("AI_MODEL_REFLECTION", "gpt-oss:20b")
        self.AI_MODEL_STRUCTURED_OUTPUT: str = os.getenv("AI_MODEL_STRUCTURED_OUTPUT", "agnes-2.5-flash")
        self.AI_MODEL_SAFETY: str = os.getenv("AI_MODEL_SAFETY", "gpt-oss:20b")
        self.AI_MODEL_FALLBACK: str = os.getenv("AI_MODEL_FALLBACK", "gpt-oss:20b")
        # Embedding configuration. EMBEDDING_PROVIDER is INDEPENDENT from
        # AI_PROVIDER (chat provider) because not every chat provider supports
        # embeddings (e.g., Groq has chat but no embeddings endpoint). When
        # EMBEDDING_PROVIDER is unset or its credentials are missing, the
        # embedding layer falls back to a deterministic mock (SHA-256 based)
        # so semantic search endpoints stay reachable instead of 500ing.
        self.EMBEDDING_PROVIDER: str = os.getenv("EMBEDDING_PROVIDER", "mock").strip().lower()
        self.EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "").strip() or "text-embedding-3-small"
        # Embedding dimension - separate from token count. Must match the
        # configured EMBEDDING_MODEL (1536 for text-embedding-3-small /
        # text-embedding-ada-002; 3072 for text-embedding-3-large).
        self.EMBEDDING_DIMENSION: int = int(os.getenv("EMBEDDING_DIMENSION", "1536"))
        # Bounded timeout (seconds) for real provider calls. Prevents
        # the request from hanging indefinitely on a slow/unavailable
        # provider. Clamped to a safe range.
        try:
            _ai_timeout = int(os.getenv("AI_TIMEOUT_SECONDS", "30"))
        except ValueError:
            _ai_timeout = 30
        self.AI_TIMEOUT_SECONDS: int = max(5, min(120, _ai_timeout))

        # Rate Limiting Configuration
        # All limits are per-identity (user_id for authenticated, IP for unauthenticated).
        # RATE_LIMIT_ENABLED: Master switch to enable/disable rate limiting globally.
        self.RATE_LIMIT_ENABLED: bool = os.getenv("RATE_LIMIT_ENABLED", "true").lower() in ["true", "1", "t"]

        # AI endpoints (chat, verify, roadmap, missions, onboarding completion)
        # These are the most expensive as they invoke the AI provider.
        self.RATE_LIMIT_AI_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_AI_PER_MINUTE", "10"))
        self.RATE_LIMIT_AI_PER_HOUR: int = int(os.getenv("RATE_LIMIT_AI_PER_HOUR", "30"))

        # Authentication endpoints (signup, login, refresh, logout)
        # Stricter protection to prevent credential stuffing / brute force.
        self.RATE_LIMIT_AUTH_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_AUTH_PER_MINUTE", "10"))
        auth_hour = os.getenv("RATE_LIMIT_AUTH_PER_HOUR")
        if auth_hour is None:
            self.RATE_LIMIT_AUTH_PER_HOUR: int = self.RATE_LIMIT_AUTH_PER_MINUTE * 60
        else:
            self.RATE_LIMIT_AUTH_PER_HOUR: int = int(auth_hour)

        # General API endpoints (memory search, roadmap GET, missions GET, evaluations, etc.)
        self.RATE_LIMIT_GENERAL_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_GENERAL_PER_MINUTE", "60"))

