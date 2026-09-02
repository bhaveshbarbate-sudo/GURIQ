"""
embedding.py - Embedding generation wrapper for GURIQ

Provides deterministic mock embeddings and real-provider embeddings via LiteLLM.
Intended to be used by Phase 2.9d-B semantic memory retrieval.

No network calls in mock mode - SHA-256 deterministic.
Real mode uses LiteLLM's embeddings API with configured EMBEDDING_MODEL.
"""

from __future__ import annotations

import hashlib
import math
import struct
from typing import List, Optional

from .providers import ProviderConfig, _has_provider_key, ProviderConfigError, ProviderError
from app.config import Settings

# ---------------------------------------------------------------------------
# Configuration defaults
# ---------------------------------------------------------------------------

# Default embedding model name when EMBEDDING_MODEL is not set in env.
# Note: this is only used when EMBEDDING_PROVIDER is configured AND its
# credentials are available. Otherwise the embedding layer falls back to
# the deterministic mock (which has no model requirement).
DEFAULT_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_EMBEDDING_DIMENSION = Settings().EMBEDDING_DIMENSION


def _load_embedding_config() -> ProviderConfig:
    """
    Load embedding-specific configuration from environment.

    Independent from AI_PROVIDER (chat provider) because not every chat
    provider supports embeddings. EMBEDDING_PROVIDER defaults to "mock"
    which uses the deterministic SHA-256 based vector and never hits a
    network — so semantic search endpoints stay reachable even when no
    real embedding provider is configured.

    Returns:
        A ProviderConfig populated with embedding_* env vars.
    """
    settings = Settings()
    provider = settings.EMBEDDING_PROVIDER
    model = settings.EMBEDDING_MODEL

    # Embedding-only config inherits timeout/clamping behavior from chat
    # config for consistency.
    from .providers import _load_config as _load_chat_config
    chat_cfg = _load_chat_config()

    return ProviderConfig(
        provider=provider,
        model=model,
        temperature=chat_cfg.temperature,
        max_tokens=chat_cfg.max_tokens,
        timeout_seconds=chat_cfg.timeout_seconds,
    )

# ---------------------------------------------------------------------------
# Mock embedding implementation
# ---------------------------------------------------------------------------

# Providers that DO support chat completions but DO NOT support an
# /embeddings endpoint. Configuring these as EMBEDDING_PROVIDER would
# crash every memory search with an upstream 4xx/5xx. We fall back to
# the deterministic mock so semantic search stays reachable instead of
# surfacing the misconfiguration as a 500.
#
# Keep this list conservative: only add a provider here when its
# embedding endpoint is genuinely absent from the LiteLLM surface.
_NO_EMBEDDING_PROVIDERS = frozenset({
    "groq",
})


def _mock_embedding(text: str, dimension: int) -> List[float]:
    """Deterministic mock embedding.

    Uses SHA-256 of the UTF-8 encoded text to generate a pseudo-random
    vector. The hash bytes are converted to a deterministic sequence
    of floats in [-1, 1], then the final vector is normalized to unit length.

    Guarantees:
      - Same input -> same output (deterministic)
      - No NaN/inf values
      - Normalized to unit length (cosine similarity works)
      - Stable across runs/processes
    """
    # Hash the text - deterministic across runs
    digest = hashlib.sha256(text.encode('utf-8')).digest()
    # Convert bytes to floats in [0, 1) by dividing by 255
    floats = [b / 255.0 for b in digest]
    # Map to [-1, 1] range for better distribution
    floats = [2.0 * x - 1.0 for x in floats]
    # Repeat/truncate to exact dimension FIRST
    if len(floats) >= dimension:
        result = floats[:dimension]
    else:
        # Repeat the pattern to reach dimension
        repeated = floats * ((dimension // len(floats)) + 1)
        result = repeated[:dimension]
    # NOW normalize to unit length
    norm = math.sqrt(sum(x * x for x in result))
    if norm > 0:
        result = [x / norm for x in result]
    else:
        # Fallback - shouldn't happen with SHA-256
        result = [1.0 / math.sqrt(dimension)] * dimension
    return result

# ---------------------------------------------------------------------------
# Real provider embedding
# ---------------------------------------------------------------------------

def _real_embedding(text: str, config: ProviderConfig, dimension: int) -> List[float]:
    """Real embedding via LiteLLM.

    Uses LiteLLM's embeddings endpoint. Falls back to mock if the provider
    does not expose an embeddings API.
    """
    try:
        import litellm  # type: ignore
    except ImportError:
        # LiteLLM not available - fall back to mock
        return _mock_embedding(text, dimension)

    # LiteLLM expects model in "provider/model" format for most providers.
    # For embedding providers we ALWAYS add the provider prefix when it's
    # missing, because the chat-side `_normalize_model_for_provider` is
    # intentionally chat-only (Groq, etc.) and embedding providers
    # (openai, cohere, voyage, ...) may carry an unprefixed EMBEDDING_MODEL
    # in env. Without this prefix, embedding calls against providers that
    # don't expose an /embeddings endpoint (e.g., Groq) raise obscure
    # upstream errors that surface as a 500 in /memory/search.
    litellm_model = config.model.strip()
    provider = config.provider.lower()
    if provider and not litellm_model.startswith(provider + '/'):
        litellm_model = f"{provider}/{litellm_model}"

    try:
        response = litellm.embeddings(
            model=litellm_model,
            input=[text],
            dimensions=dimension,
        )
        vec = response['data'][0]['embedding']
        if len(vec) != dimension:
            # Provider returned different dimension - fail explicitly
            raise ProviderConfigError(
                f"Embedding dimension mismatch: expected {dimension}, got {len(vec)}"
            )
        return vec
    except ProviderError:
        # Re-raise our own error types (ProviderConfigError, ProviderAuthError, etc.)
        raise
    except Exception as exc:
        # Translate other LiteLLM errors to project abstraction
        raise ProviderError(f"Embedding call failed: {exc}") from exc

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_config() -> ProviderConfig:
    """Return the current embedding configuration."""
    return _load_embedding_config()


def embed(text: str, config: Optional[ProviderConfig] = None, *, dimension: Optional[int] = None) -> List[float]:
    """Generate an embedding for the given text.

    Args:
        text: The text to embed.
        config: Optional explicit configuration. If None, loads from env.
        dimension: Optional explicit dimension override. If provided, uses this dimension.

    Returns:
        A list of floats representing the embedding vector.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    cfg = config or get_config()
    # Use explicit dimension, or fall back to EMBEDDING_DIMENSION from settings
    dim = dimension if dimension is not None else DEFAULT_EMBEDDING_DIMENSION
    # Validate dimension is positive and reasonable
    if dim <= 0 or dim > 8192:
        raise ProviderConfigError(f"Invalid embedding dimension: {dim}")

    # Choose mock or real based on credentials.
    # Safe default: if the configured embedding provider is "mock" OR its
    # credentials aren't set OR the provider is known not to expose an
    # embeddings endpoint, fall back to the deterministic mock embedding
    # so semantic search endpoints stay reachable instead of 500ing.
    if (
        cfg.provider == "mock"
        or not _has_provider_key(cfg.provider)
        or cfg.provider.lower() in _NO_EMBEDDING_PROVIDERS
    ):
        return _mock_embedding(text, dim)
    else:
        return _real_embedding(text, cfg, dim)

# Re-export for convenience
__all__ = ["embed", "get_config"]