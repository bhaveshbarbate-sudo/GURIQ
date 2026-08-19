import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the backend directory (parent of app directory)
backend_dir = Path(__file__).parent.parent
load_dotenv(backend_dir / ".env")


class Settings:
    DEBUG: bool = os.getenv("DEBUG", "False").lower() in ["true", "1", "t"]
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./guriq.db")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")

    # AI / Nova configuration. Provider keys (OPENAI_API_KEY, etc.)
    # are read directly by LiteLLM from the environment and are NOT
    # stored on the Settings object.
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "mock")
    AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4o-mini")
    AI_TEMPERATURE: float = float(os.getenv("AI_TEMPERATURE", "0.7"))
    AI_MAX_TOKENS: int = int(os.getenv("AI_MAX_TOKENS", "1000"))
    # Bounded timeout (seconds) for real provider calls. Prevents
    # the request from hanging indefinitely on a slow/unavailable
    # provider. Clamped to a safe range.
    try:
        _ai_timeout = int(os.getenv("AI_TIMEOUT_SECONDS", "30"))
    except ValueError:
        _ai_timeout = 30
    AI_TIMEOUT_SECONDS: int = max(5, min(120, _ai_timeout))

