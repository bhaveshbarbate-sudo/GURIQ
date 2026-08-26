"""
AI Provider Routing
-------------------
Abstraction layer over AI model providers.

Design:
- Uses LiteLLM as the unified interface when available.
- Falls back to a deterministic mock provider when:
    * AI_PROVIDER is set to "mock" (default), OR
    * LiteLLM is not installed, OR
    * No provider API keys are configured.
- Never hard-codes API keys. Keys are read from the environment
  via LiteLLM's standard conventions (OPENAI_API_KEY, ANTHROPIC_API_KEY, etc.).
- Never logs API keys or full prompts in production.
- All provider errors are caught and translated to ProviderError
  subclasses. The client-facing API never sees raw provider internals.
- Real provider calls are bounded by AI_TIMEOUT_SECONDS (from Settings).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import List, Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------

class ProviderError(Exception):
    """Base class for AI provider errors. Safe to expose to clients."""


class ProviderConfigError(ProviderError):
    """Provider is misconfigured (missing key, invalid model, etc.)."""


class ProviderAuthError(ProviderError):
    """Provider rejected the credentials."""


class ProviderRateLimitError(ProviderError):
    """Provider rate-limited the request."""


class ProviderTimeoutError(ProviderError):
    """Provider call timed out."""


class ProviderUnavailableError(ProviderError):
    """Provider is unreachable or returned a 5xx-class error."""


class ProviderResponseError(ProviderError):
    """Provider returned a malformed or unexpected response."""


# ---------------------------------------------------------------------------
# Config / Result dataclasses
# ---------------------------------------------------------------------------

@dataclass
class ProviderConfig:
    """Configuration for the AI provider."""

    provider: str
    model: str
    temperature: float
    max_tokens: int
    timeout_seconds: int = 30


@dataclass
class ProviderResult:
    """Result of a provider call."""

    content: str
    provider: str
    model: str


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------

def _load_config() -> ProviderConfig:
    """
    Load provider configuration from environment.

    Returns:
        A ProviderConfig with safe defaults.
    """
    provider = (os.getenv("AI_PROVIDER") or "mock").strip().lower()
    model = (os.getenv("AI_MODEL") or "gpt-4o-mini").strip()

    try:
        temperature = float(os.getenv("AI_TEMPERATURE") or "0.7")
    except ValueError:
        temperature = 0.7
    temperature = max(0.0, min(2.0, temperature))

    try:
        max_tokens = int(os.getenv("AI_MAX_TOKENS") or "1000")
    except ValueError:
        max_tokens = 1000
    max_tokens = max(1, min(8000, max_tokens))

    try:
        timeout_seconds = int(os.getenv("AI_TIMEOUT_SECONDS") or "30")
    except ValueError:
        timeout_seconds = 30
    timeout_seconds = max(5, min(120, timeout_seconds))

    return ProviderConfig(
        provider=provider,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout_seconds=timeout_seconds,
    )


def _has_provider_key(provider: str) -> bool:
    """
    Check whether an API key is configured for the given provider.

    Args:
        provider: The provider name (e.g., "openai", "anthropic").

    Returns:
        True if a relevant API key env var is set and non-empty.
    """
    key_map = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
        "cohere": "COHERE_API_KEY",
        "mistral": "MISTRAL_API_KEY",
        "groq": "GROQ_API_KEY",
        "azure": "AZURE_API_KEY",
    }
    env_var = key_map.get(provider.lower())
    if not env_var:
        return False
    value = os.getenv(env_var)
    return bool(value and value.strip())


def credentials_configured(provider: str) -> bool:
    """Public check: whether credentials are configured for the given provider."""
    return _has_provider_key(provider)


# ---------------------------------------------------------------------------
# Mock provider
# ---------------------------------------------------------------------------

def _mock_complete(
    messages: List[dict],
    config: ProviderConfig,
) -> ProviderResult:
    """
    Deterministic mock provider used when no real provider is configured.

    Echoes a helpful placeholder so the system is testable end-to-end
    without making external calls or requiring API keys.

    For roadmap generation/modification requests, returns a valid
    fenced JSON block so the roadmap parser can succeed.
    For mission generation requests, returns a valid fenced JSON block
    so the mission parser can succeed.

    Args:
        messages: The assembled message list (system + history + user).
        config: The provider configuration.

    Returns:
        A ProviderResult with a placeholder reply.
    """
    last_user = ""
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            last_user = str(m.get("content", ""))
            break

    # Detect roadmap generation request
    is_roadmap_generation = "generate my personalized learning roadmap" in last_user.lower()
    # Detect roadmap modification request
    is_roadmap_modification = "produce my updated roadmap" in last_user.lower()
    # Detect mission generation request
    is_mission_generation = "generate my daily mission set" in last_user.lower()

    if is_roadmap_generation or is_roadmap_modification:
        # Return a valid fenced JSON block for roadmap parsing
        import json
        mock_roadmap = {
            "goal": "Learn Python programming fundamentals",
            "duration_days": 30,
            "summary": "A structured 30-day plan to master Python basics including variables, control flow, functions, and data structures.",
            "phases": [
                {
                    "order": 1,
                    "title": "Python Basics",
                    "description": "Learn variables, data types, basic operators, and simple input/output operations."
                },
                {
                    "order": 2,
                    "title": "Control Flow",
                    "description": "Master if/else statements, loops (for, while), and conditional logic."
                },
                {
                    "order": 3,
                    "title": "Functions",
                    "description": "Understand function definition, parameters, return values, and scope."
                },
                {
                    "order": 4,
                    "title": "Data Structures",
                    "description": "Work with lists, dictionaries, sets, and tuples for data organization."
                }
            ]
        }
        reply = (
            "Nova is initialized and ready. "
            f"(mock provider, model={config.model}) "
            "Here is your personalized learning roadmap:\n\n"
            f"```json\n{json.dumps(mock_roadmap, indent=2)}\n```"
        )
    elif is_mission_generation:
        # Return a valid fenced JSON block for mission parsing
        import json
        mock_missions = {
            "missions": [
                {
                    "milestone_index": 1,
                    "mission_type": "learn",
                    "difficulty": "beginner",
                    "title": "Learn Python Variables",
                    "description": "Read about Python variables, data types, and basic operators. Complete the exercises in the Python basics tutorial.",
                    "rationale": "This mission advances milestone 1 (Python Basics) by building foundational knowledge of variables and data types."
                },
                {
                    "milestone_index": 1,
                    "mission_type": "practice",
                    "difficulty": "beginner",
                    "title": "Practice Variable Assignment",
                    "description": "Write a Python script that declares variables of different types (int, float, string, boolean) and prints them.",
                    "rationale": "This mission reinforces milestone 1 (Python Basics) through hands-on practice with variable assignment."
                }
            ]
        }
        reply = (
            "Nova is initialized and ready. "
            f"(mock provider, model={config.model}) "
            "Here is your daily mission set:\n\n"
            f"```json\n{json.dumps(mock_missions, indent=2)}\n```"
        )
    else:
        reply = (
            "Nova is initialized and ready. "
            f"(mock provider, model={config.model}) "
            f"You said: {last_user[:200]}"
        )

    return ProviderResult(
        content=reply,
        provider="mock",
        model=config.model,
    )


# ---------------------------------------------------------------------------
# Real provider (LiteLLM)
# ---------------------------------------------------------------------------

def _classify_litellm_error(exc: Exception) -> ProviderError:
    """
    Translate a LiteLLM/provider exception into a safe ProviderError subclass.

    Never includes the original message in the returned error — only the
    exception class name is logged. The returned error has a generic,
    client-safe message.
    """
    cls_name = type(exc).__name__
    msg = str(exc).lower()

    # Log only the class name and a short, redacted hint. Never log the
    # full message (it may contain prompts or partial keys).
    logger.warning("AI provider error: %s", cls_name)

    # Authentication / invalid key
    if "auth" in cls_name.lower() or "authentication" in msg or "api key" in msg or "invalid api key" in msg:
        return ProviderAuthError("AI provider rejected the credentials.")

    # Rate limiting
    if "rate" in cls_name.lower() or "rate limit" in msg or "429" in msg:
        return ProviderRateLimitError("AI provider rate limit reached.")

    # Timeout
    if "timeout" in cls_name.lower() or "timeout" in msg:
        return ProviderTimeoutError("AI provider request timed out.")

    # Not found / invalid model
    if "notfound" in cls_name.lower() or "not_found" in cls_name.lower() or "invalid model" in msg or "model not found" in msg:
        return ProviderConfigError("AI provider model is invalid or unavailable.")

    # Connection / availability
    if "connection" in cls_name.lower() or "serviceunavailable" in cls_name.lower() or "unavailable" in msg or "503" in msg or "502" in msg or "500" in msg:
        return ProviderUnavailableError("AI provider is temporarily unavailable.")

    # Default: generic provider error
    return ProviderError("AI provider call failed.")


def _normalize_model_for_provider(provider: str, model: str) -> str:
    """
    Normalize the model identifier for the given provider.

    LiteLLM expects model identifiers in the format "provider/model-name".
    For some providers (like Groq), the configured model may not include
    the provider prefix, so we add it here.

    Args:
        provider: The provider name (e.g., "groq", "openai", "anthropic").
        model: The configured model name (e.g., "openai/gpt-oss-120b", "gpt-4o-mini").

    Returns:
        The normalized model identifier for LiteLLM.
    """
    provider_lower = provider.lower().strip()
    model_stripped = model.strip()

    # For Groq, ensure the model is prefixed with "groq/" unless it already is.
    if provider_lower == "groq":
        if not model_stripped.startswith("groq/"):
            return f"groq/{model_stripped}"
        return model_stripped

    # For other providers, preserve existing behavior (model as-is).
    return model_stripped


def _litellm_complete(
    messages: List[dict],
    config: ProviderConfig,
) -> ProviderResult:
    """
    Call a real provider via LiteLLM.

    LiteLLM is imported lazily so the module is optional. If LiteLLM
    is not installed, this function raises ProviderConfigError.

    Args:
        messages: The assembled message list.
        config: The provider configuration.

    Returns:
        A ProviderResult from the provider.

    Raises:
        ProviderError subclass: If the call fails for any reason.
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        raise ProviderConfigError(
            "LiteLLM is not installed. Install 'litellm' or set AI_PROVIDER=mock."
        )

    # Normalize the model identifier for the provider (e.g., add "groq/" prefix for Groq).
    litellm_model = _normalize_model_for_provider(config.provider, config.model)

    try:
        response = litellm.completion(
            model=litellm_model,
            messages=messages,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            timeout=config.timeout_seconds,
        )
    except Exception as exc:
        raise _classify_litellm_error(exc) from exc

    try:
        content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ProviderResponseError("AI provider returned an unexpected response.")

    if not isinstance(content, str):
        content = str(content)

    return ProviderResult(
        content=content,
        provider=config.provider,
        model=config.model,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def complete(
    messages: List[dict],
    config: Optional[ProviderConfig] = None,
) -> ProviderResult:
    """
    Route a completion request to the configured provider.

    Routing logic:
    1. If config.provider == "mock", use the mock provider.
    2. If no API key is configured for the requested provider, fall
       back to the mock provider (safe default).
    3. Otherwise, attempt a real LiteLLM call.

    Args:
        messages: The assembled message list (list of {"role", "content"}).
        config: Optional explicit config. If None, loads from env.

    Returns:
        A ProviderResult.

    Raises:
        ProviderError subclass: If the real provider call fails.
        ValueError: If messages is malformed.
    """
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list.")

    cfg = config or _load_config()

    # Safe default: mock provider.
    if cfg.provider == "mock":
        return _mock_complete(messages, cfg)

    # If no API key is configured, fall back to mock rather than failing.
    if not _has_provider_key(cfg.provider):
        logger.info(
            "No API key configured for provider '%s'; using mock provider.",
            cfg.provider,
        )
        return _mock_complete(messages, cfg)

    return _litellm_complete(messages, cfg)


def verify_real_provider(
    config: Optional[ProviderConfig] = None,
) -> ProviderResult:
    """
    Make a tiny test call to the real provider to verify connectivity.

    This is intentionally separate from `complete()` so it can be
    invoked from a dedicated verification endpoint without affecting
    normal chat traffic.

    Behavior:
    - If provider is "mock" or no credentials are configured, raises
      ProviderConfigError (caller should report "not configured").
    - Otherwise, sends a minimal 1-token request and returns the result.

    Args:
        config: Optional explicit config. If None, loads from env.

    Returns:
        A ProviderResult from the real provider.

    Raises:
        ProviderConfigError: If provider is mock or credentials are missing.
        ProviderError subclass: If the call fails.
    """
    cfg = config or _load_config()

    if cfg.provider == "mock":
        raise ProviderConfigError("AI_PROVIDER is set to 'mock'; no real provider to verify.")

    if not _has_provider_key(cfg.provider):
        raise ProviderConfigError(
            f"No API key configured for provider '{cfg.provider}'."
        )

    # Minimal probe: ask for a 1-token reply.
    probe_messages = [
        {"role": "system", "content": "You are a connectivity probe. Reply with the single word: OK."},
        {"role": "user", "content": "ping"},
    ]

    # Use a larger max_tokens for the probe because some models (like gpt-oss)
    # output reasoning tokens that count against the token budget.
    probe_config = ProviderConfig(
        provider=cfg.provider,
        model=cfg.model,
        temperature=0.0,
        max_tokens=200,
        timeout_seconds=cfg.timeout_seconds,
    )

    return _litellm_complete(probe_messages, probe_config)


def get_config() -> ProviderConfig:
    """Return the current provider configuration."""
    return _load_config()


def get_mode() -> str:
    """
    Return the current operating mode.

    Returns:
        "mock" if the provider is mock or no credentials are configured.
        "real" if a real provider is configured and credentials are present.
    """
    cfg = _load_config()
    if cfg.provider == "mock":
        return "mock"
    if not _has_provider_key(cfg.provider):
        return "mock"
    return "real"
