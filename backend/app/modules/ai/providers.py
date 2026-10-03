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
- Token usage is tracked for all LLM requests.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import List, Optional

logger = logging.getLogger(__name__)

# Import routing for model resolution
from app.modules.ai.routing import get_model_for_task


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
    _usage: Optional[dict] = None  # {"input_tokens": int, "output_tokens": int, "total_tokens": int}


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
        "freellmapi": "FREELLM_API_KEY",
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

    Raises:
        ValueError: If ``model`` is empty.
    """
    provider_lower = provider.lower().strip()
    model_stripped = model.strip()

    if not model_stripped:
        raise ValueError(
            f"AI model must be a non-empty string for provider "
            f"'{provider_lower}'."
        )

    # For Groq, ensure the model is prefixed with "groq/" unless it already is.
    if provider_lower == "groq":
        if not model_stripped.startswith("groq/"):
            return f"groq/{model_stripped}"
        return model_stripped

    # For FreeLLMAPI, do NOT prefix the model name.
    if provider_lower == "freellmapi":
        return model_stripped

    # P0.5: every remaining LiteLLM-native provider expects a "provider/model"
    # identifier. This function previously fell off the end and implicitly
    # returned None for all of them, so selecting any provider other than
    # groq/freellmapi called litellm.completion(model=None).
    #
    # Map our provider names onto LiteLLM's expected prefixes where they
    # differ, then prefix anything still unprefixed.
    litellm_prefix_map = {
        "google": "gemini",
        "azure": "azure",
    }
    prefix = litellm_prefix_map.get(provider_lower, provider_lower)
    if "/" in model_stripped:
        # Already carries a provider segment (e.g. "openai/gpt-4o-mini").
        return model_stripped
    return f"{prefix}/{model_stripped}"


def _litellm_complete(
    messages: List[dict],
    config: ProviderConfig,
) -> ProviderResult:
    """
    Call a real provider via LiteLLM.

    LiteLLM is imported lazily so the module is optional. If LiteLLM
    is not installed, this function raises ProviderConfigError.

    For FreeLLMAPI, we bypass LiteLLM entirely and make a direct HTTP call
    since LiteLLM cannot properly route to custom endpoints without
    explicit provider specification.

    Args:
        messages: The assembled message list.
        config: The provider configuration.

    Returns:
        A ProviderResult from the provider.

    Raises:
        ProviderError subclass: If the call fails for any reason.
    """
    # Special handling for FreeLLMAPI - bypass LiteLLM and use direct HTTP
    if config.provider == "freellmapi":
        return _freellmapi_direct_complete(messages, config)

    try:
        import litellm  # type: ignore
    except ImportError:
        raise ProviderConfigError(
            "LiteLLM is not installed. Install 'litellm' or set AI_PROVIDER=mock."
        )

    # Normalize the model identifier for the provider (e.g., add "groq/" prefix for Groq).
    litellm_model = _normalize_model_for_provider(config.provider, config.model)

    # Prepare kwargs for litellm.completion
    completion_kwargs = {
        "model": litellm_model,
        "messages": messages,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "timeout": config.timeout_seconds,
    }
    # For FreeLLMAPI, support custom base URL via environment variable
    if config.provider == "freellmapi":
        api_base = os.getenv("FREELLM_API_BASE")
        if api_base:
            completion_kwargs["api_base"] = api_base

    try:
        response = litellm.completion(**completion_kwargs)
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
        _usage=_extract_usage(response),
    )


def _extract_usage(response) -> Optional[dict]:
    """
    Safely extract usage metadata from a LiteLLM response.

    Returns:
        Dict with input_tokens, output_tokens, total_tokens, or None if not available.
    """
    try:
        usage = getattr(response, "usage", None) or (response.get("usage") if isinstance(response, dict) else None)
        if not usage:
            return None

        def _safe_get(obj, key):
            if isinstance(obj, dict):
                return obj.get(key)
            return getattr(obj, key, None)

        input_tokens = _safe_get(usage, "prompt_tokens")
        output_tokens = _safe_get(usage, "completion_tokens")
        total_tokens = _safe_get(usage, "total_tokens")

        # Coerce to int (LiteLLM may return None for any of these).
        def _to_int(v):
            if v is None:
                return None
            try:
                return int(v)
            except (TypeError, ValueError):
                return None

        return {
            "input_tokens": _to_int(input_tokens),
            "output_tokens": _to_int(output_tokens),
            "total_tokens": _to_int(total_tokens),
        }
    except Exception:
        # Defensive: never break the request because we couldn't parse usage.
        logger.debug("Unable to extract usage metadata from provider response.")
        return None


def _freellmapi_direct_complete(
    messages: List[dict],
    config: ProviderConfig,
) -> ProviderResult:
    """
    Call FreeLLMAPI directly via HTTP since LiteLLM cannot properly
    route to custom endpoints without explicit provider specification.

    Args:
        messages: The assembled message list.
        config: The provider configuration.

    Returns:
        A ProviderResult from FreeLLMAPI.

    Raises:
        ProviderError subclass: If the call fails for any reason.
    """
    import json
    import urllib.error
    import urllib.request

    api_key = os.getenv("FREELLM_API_KEY")
    if not api_key:
        raise ProviderConfigError("FREELLM_API_KEY is not configured")

    api_base = os.getenv("FREELLM_API_BASE", "http://localhost:3001/v1")
    # Remove trailing slash if present
    api_base = api_base.rstrip("/")

    url = f"{api_base}/chat/completions"

    # Prepare request data
    data = {
        "model": config.model,
        "messages": messages,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "stream": False,
    }

    # Prepare headers
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    # Prepare request
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        # Make the request with timeout
        with urllib.request.urlopen(req, timeout=config.timeout_seconds) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # Handle HTTP errors (4xx, 5xx)
        error_body = e.read().decode("utf-8") if e.fp else ""
        logger.warning("FreeLLMAPI HTTP error: %s %s", e.code, error_body[:200])
        if e.code == 429:
            raise ProviderRateLimitError("FreeLLMAPI rate limit reached.")
        elif 500 <= e.code < 600:
            raise ProviderUnavailableError("FreeLLMAPI is temporarily unavailable.")
        else:
            raise ProviderResponseError(f"FreeLLMAPI returned HTTP {e.code}")
    except urllib.error.URLError as e:
        # Handle connection errors
        logger.warning("FreeLLMAPI connection error: %s", str(e))
        raise ProviderUnavailableError("FreeLLMAPI is temporarily unavailable.")
    except Exception as e:
        # Handle other errors (JSON decode, etc.)
        logger.warning("FreeLLMAPI request failed: %s", type(e).__name__)
        raise ProviderError("FreeLLMAPI call failed.")

    # Extract content from OpenAI-compatible response
    try:
        content = response_data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ProviderResponseError("FreeLLMAPI returned an unexpected response.")

    if not isinstance(content, str):
        content = str(content)

    # Extract usage information
    usage = None
    if "usage" in response_data and isinstance(response_data["usage"], dict):
        usage_info = response_data["usage"]
        usage = {
            "input_tokens": usage_info.get("prompt_tokens"),
            "output_tokens": usage_info.get("completion_tokens"),
            "total_tokens": usage_info.get("total_tokens"),
        }
        # Convert None values to ints where possible, otherwise leave as None
        def _to_int(v):
            if v is None:
                return None
            try:
                return int(v)
            except (TypeError, ValueError):
                return None
        if usage:
            usage = {
                "input_tokens": _to_int(usage.get("input_tokens")),
                "output_tokens": _to_int(usage.get("output_tokens")),
                "total_tokens": _to_int(usage.get("total_tokens")),
            }

    return ProviderResult(
        content=content,
        provider=config.provider,
        model=config.model,
        _usage=usage,
    )


def _track_token_usage(
    *,
    user_id: Optional[int],
    feature: Optional[str],
    provider: str,
    model: str,
    usage: Optional[dict],
    duration_ms: int,
    success: bool,
) -> None:
    """
    Persist a token usage record. Never raises.

    This is intentionally fire-and-forget: any DB error is caught and logged
    so that token tracking never breaks the underlying LLM request.

    P0.5: system-level calls (no authenticated user) are recorded with
    ``user_id = NULL``, not a sentinel ``0``. ``token_usage.user_id`` is a
    nullable FK to ``users.id``; writing ``0`` violated that foreign key
    (no user has id 0) and the resulting IntegrityError was swallowed,
    silently discarding every system-level usage record. NULL is exactly
    what the nullable column is for.
    """
    try:
        # Lazy imports to avoid circular dependencies at module load time.
        from app.modules.ai.models import TokenUsage
        from app.database.session import SessionLocal

        input_tokens = None
        output_tokens = None
        total_tokens = None
        if usage:
            input_tokens = usage.get("input_tokens")
            output_tokens = usage.get("output_tokens")
            total_tokens = usage.get("total_tokens")

        # NULL (not a sentinel) when there is no authenticated user; the
        # column is explicitly nullable for exactly this case.
        record_user_id = user_id

        # feature is required (NOT NULL). Use "system" when not supplied.
        record_feature = feature if feature else "system"

        session = SessionLocal()
        try:
            row = TokenUsage(
                user_id=record_user_id,
                feature=record_feature,
                provider=provider,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
                request_duration_ms=duration_ms,
                success=1 if success else 0,
            )
            session.add(row)
            session.commit()
        except Exception as exc:
            # DB write failure must NEVER break the LLM request.
            session.rollback()
            logger.warning("Failed to persist token usage record: %s", type(exc).__name__)
        finally:
            session.close()
    except Exception as exc:
        # Defensive: even if imports or session creation fail, swallow it.
        logger.warning("Token tracking failed: %s", type(exc).__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def complete(
    messages: List[dict],
    config: Optional[ProviderConfig] = None,
    *,
    feature: Optional[str] = None,
    task_type: Optional[str] = None,
    user_id: Optional[int] = None,
) -> ProviderResult:
    """
    Route a completion request to the configured provider, with optional fallback.

    Routing / fallback logic:
    1. Resolve the provider configuration (provider, model, etc.).
    2. If a task_type is supplied, resolve the model for that task via
       ``routing.get_model_for_task`` (primary model).
    3. Attempt the primary provider call.
    4. If the call raises a *retryable* ProviderError (timeout, rate‑limit,
       unavailable 5xx), automatically attempt a single fallback using the
       ``AI_MODEL_FALLBACK`` configuration (same provider, fallback model).
    5. Record a single ``TokenUsage`` row representing the *final* outcome –
       i.e. the model that actually produced a response (or the failing
       provider if both attempts failed).
    6. Do NOT retry or fallback for programming / authentication errors –
       those are surfaced directly to the caller.

    Args:
        messages: The assembled message list (list of {"role", "content"}).
        config: Optional explicit config. If None, loads from env.
        feature: Optional feature/task name for token usage tracking
            (e.g., "nova_chat", "roadmap_generation").
        task_type: Optional task type for model routing. If provided,
            the model will be selected based on task type rather than
            the config model. Supported types: nova_conversation,
            roadmap_generation, mission_generation, reflection,
            structured_output, safety, reasoning.
        user_id: Optional user ID for token usage tracking. If None,
            no user context is recorded (provider/system calls).

    Returns:
        A ProviderResult.

    Raises:
        ProviderError subclass: If both primary and fallback provider calls fail.
        ValueError: If ``messages`` is malformed.
    """
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list.")

    cfg = config or _load_config()
    started = time.monotonic()

    # Resolve model for task_type if provided
    if task_type and cfg.provider != "mock":
        try:
            routed_model, _ = get_model_for_task(task_type)
            # Override config model only if different
            if routed_model != cfg.model:
                logger.info(
                    "Routing to model %s for task_type %s (was %s)",
                    routed_model,
                    task_type,
                    cfg.model,
                )
                cfg = ProviderConfig(
                    provider=cfg.provider,
                    model=routed_model,
                    temperature=cfg.temperature,
                    max_tokens=cfg.max_tokens,
                    timeout_seconds=cfg.timeout_seconds,
                )
        except ValueError as e:
            logger.warning("Invalid task_type %s: %s", task_type, e)
            # Proceed with original config if task_type unknown
            pass

    def _attempt_call(conf: ProviderConfig) -> ProviderResult:
        """Execute a single provider call with the given config.

        P0.3: the mock provider is only ever used when it was *deliberately*
        selected via ``AI_PROVIDER=mock``. A missing API key for a real
        provider used to fall through to the mock, which returned fabricated
        Nova replies (and fabricated roadmap/mission JSON) with HTTP 200 --
        so a misconfigured production deployment silently served invented data
        that downstream code then persisted as if it were real.

        Production failure must look like failure: a missing key now raises
        ProviderConfigError, which is non-retryable and surfaces to the
        caller as a 503.
        """
        if conf.provider == "mock":
            return _mock_complete(messages, conf)
        if not _has_provider_key(conf.provider):
            raise ProviderConfigError(
                f"No API key configured for provider '{conf.provider}'. "
                f"Refusing to fall back to the mock provider: fabricated "
                f"output must never be returned as a real AI response. "
                f"Set the relevant API key env var, or set "
                f"AI_PROVIDER=mock explicitly for local development."
            )
        return _litellm_complete(messages, conf)

    # Primary attempt
    try:
        primary_result = _attempt_call(cfg)
        final_result = primary_result
        success = True
        used_fallback = False
    except ProviderError as primary_err:
        # Determine if we should fallback (retryable errors)
        retryable = isinstance(
            primary_err,
            (
                ProviderTimeoutError,
                ProviderRateLimitError,
                ProviderUnavailableError,
            ),
        )
        if not retryable:
            # Non‑retryable – record failure and re‑raise
            _track_token_usage(
                user_id=user_id,
                feature=feature,
                provider=cfg.provider,
                model=cfg.model,
                usage=None,
                duration_ms=int((time.monotonic() - started) * 1000),
                success=False,
            )
            raise
        # Fallback attempt – use fallback model from settings (same provider)
        fallback_model = os.getenv("AI_MODEL_FALLBACK", "gpt-oss-20b")
        fallback_cfg = ProviderConfig(
            provider=cfg.provider,
            model=fallback_model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
            timeout_seconds=cfg.timeout_seconds,
        )
        try:
            fallback_result = _attempt_call(fallback_cfg)
            final_result = fallback_result
            used_fallback = True
            success = True
        except ProviderError as fallback_err:
            # Both primary and fallback failed – record failure for primary config
            _track_token_usage(
                user_id=user_id,
                feature=feature,
                provider=cfg.provider,
                model=cfg.model,
                usage=None,
                duration_ms=int((time.monotonic() - started) * 1000),
                success=False,
            )
            # Re‑raise the original primary error for caller insight
            raise primary_err

    # Record token usage for the *final* successful result (or the primary failure if no fallback)
    _track_token_usage(
        user_id=user_id,
        feature=feature,
        provider=final_result.provider,
        model=final_result.model,
        usage=getattr(final_result, "_usage", None),
        duration_ms=int((time.monotonic() - started) * 1000),
        success=1 if success else 0,
    )
    return final_result
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list.")

    cfg = config or _load_config()
    started = time.monotonic()

    # If task_type is provided, resolve the appropriate model
    if task_type and cfg.provider != "mock":
        try:
            routed_model, _ = get_model_for_task(task_type)
            # Override the model in config if different from default
            if routed_model != cfg.model:
                logger.info(
                    "Routing to %s for task type '%s' (was: %s)",
                    routed_model,
                    task_type,
                    cfg.model,
                )
                cfg = ProviderConfig(
                    provider=cfg.provider,
                    model=routed_model,
                    temperature=cfg.temperature,
                    max_tokens=cfg.max_tokens,
                    timeout_seconds=cfg.timeout_seconds,
                )
        except ValueError as e:
            logger.warning("Invalid task type '%s': %s. Using default model.", task_type, e)

    try:
        # Safe default: mock provider.
        if cfg.provider == "mock":
            result = _mock_complete(messages, cfg)
            _track_token_usage(
                user_id=user_id,
                feature=feature,
                provider=result.provider,
                model=result.model,
                usage=None,
                duration_ms=int((time.monotonic() - started) * 1000),
                success=True,
            )
            return result

        # If no API key is configured, fall back to mock rather than failing.
        if not _has_provider_key(cfg.provider):
            logger.info(
                "No API key configured for provider '%s'; using mock provider.",
                cfg.provider,
            )
            result = _mock_complete(messages, cfg)
            _track_token_usage(
                user_id=user_id,
                feature=feature,
                provider=result.provider,
                model=result.model,
                usage=None,
                duration_ms=int((time.monotonic() - started) * 1000),
                success=True,
            )
            return result

        result = _litellm_complete(messages, cfg)
        _track_token_usage(
            user_id=user_id,
            feature=feature,
            provider=result.provider,
            model=result.model,
            usage=getattr(result, "_usage", None),
            duration_ms=int((time.monotonic() - started) * 1000),
            success=True,
        )
        return result
    except ProviderError:
        # Record failed request (no usage data, success=False).
        _track_token_usage(
            user_id=user_id,
            feature=feature,
            provider=cfg.provider,
            model=cfg.model,
            usage=None,
            duration_ms=int((time.monotonic() - started) * 1000),
            success=False,
        )
        raise


def verify_real_provider(
    config: Optional[ProviderConfig] = None,
    *,
    user_id: Optional[int] = None,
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
        user_id: Optional user ID for token usage tracking.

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

    started = time.monotonic()
    try:
        result = _litellm_complete(probe_messages, probe_config)
        _track_token_usage(
            user_id=user_id,
            feature="provider_verify",
            provider=result.provider,
            model=result.model,
            usage=getattr(result, "_usage", None),
            duration_ms=int((time.monotonic() - started) * 1000),
            success=True,
        )
        return result
    except ProviderError:
        _track_token_usage(
            user_id=user_id,
            feature="provider_verify",
            provider=cfg.provider,
            model=cfg.model,
            usage=None,
            duration_ms=int((time.monotonic() - started) * 1000),
            success=False,
        )
        raise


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
