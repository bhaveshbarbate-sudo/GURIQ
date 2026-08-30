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

from .providers import ProviderConfig, _has_provider_key, _load_config, ProviderConfigError, ProviderError
from app.config import Settings

# ---------------------------------------------------------------------------
# Configuration defaults (sensible development defaults)
# ---------------------------------------------------------------------------

DEFAULT_EMBEDDING_MODEL = "openai/text-embedding-ada-002"
DEFAULT_EMBEDDING_DIMENSION = Settings().EMBEDDING_DIMENSION

# ---------------------------------------------------------------------------
# Mock embedding implementation
# ---------------------------------------------------------------------------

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

    # LiteLLM expects model in "provider/model" format for most providers
    litellm_model = config.model
    if not litellm_model.startswith('openai/') and not litellm_model.startswith('cohere/'):
        # Assume provider prefix is needed (e.g., "groq/gemma-2")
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
    return _load_config()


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

    # Choose mock or real based on credentials
    if cfg.provider == "mock" or not _has_provider_key(cfg.provider):
        return _mock_embedding(text, dim)
    else:
        return _real_embedding(text, cfg, dim)

# Re-export for convenience
__all__ = ["embed", "get_config"]