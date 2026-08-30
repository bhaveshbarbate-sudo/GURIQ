"""
Embedding Tests
===============
Tests for the embedding module (Phase 2.9d-B):
- Mock embedding determinism
- Embedding dimension handling
- Embedding normalization
- Provider configuration

Uses FastAPI TestClient with in-memory SQLite database and the mock AI provider.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Set test environment BEFORE importing app — tests use development configuration.
os.environ["DEBUG"] = "true"
os.environ["AI_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = "sqlite:///./test_embedding_tmp.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

import pytest
from app.modules.ai.embedding import embed, _mock_embedding, get_config, ProviderConfig
from app.config import Settings


class TestMockEmbedding:
    """Test mock embedding determinism and properties."""

    def test_mock_embedding_deterministic(self):
        """Same input should produce same embedding."""
        vec1 = _mock_embedding("test input", 1536)
        vec2 = _mock_embedding("test input", 1536)
        assert vec1 == vec2

    def test_mock_embedding_different_inputs_different(self):
        """Different inputs should produce different embeddings."""
        vec1 = _mock_embedding("input one", 1536)
        vec2 = _mock_embedding("input two", 1536)
        assert vec1 != vec2

    def test_mock_embedding_correct_dimension(self):
        """Embedding should have correct dimension."""
        vec = _mock_embedding("test", 1536)
        assert len(vec) == 1536

        vec = _mock_embedding("test", 384)
        assert len(vec) == 384

        vec = _mock_embedding("test", 768)
        assert len(vec) == 768

    def test_mock_embedding_normalized(self):
        """Embedding should be unit-normalized."""
        import math
        vec = _mock_embedding("test input", 1536)
        norm = math.sqrt(sum(x * x for x in vec))
        assert abs(norm - 1.0) < 1e-6

    def test_mock_embedding_no_nan_inf(self):
        """Embedding should not contain NaN or inf."""
        import math
        vec = _mock_embedding("test input", 1536)
        for x in vec:
            assert not math.isnan(x)
            assert not math.isinf(x)

    def test_mock_embedding_range(self):
        """Embedding values should be in [-1, 1]."""
        vec = _mock_embedding("test input", 1536)
        for x in vec:
            assert -1.0 <= x <= 1.0

    def test_mock_embedding_empty_string(self):
        """Empty string should produce valid embedding."""
        vec = _mock_embedding("", 1536)
        assert len(vec) == 1536
        import math
        norm = math.sqrt(sum(x * x for x in vec))
        assert abs(norm - 1.0) < 1e-6

    def test_mock_embedding_unicode(self):
        """Unicode input should produce valid embedding."""
        vec = _mock_embedding("Hello 世界 🌍", 1536)
        assert len(vec) == 1536
        import math
        norm = math.sqrt(sum(x * x for x in vec))
        assert abs(norm - 1.0) < 1e-6


class TestEmbedFunction:
    """Test public embed() function."""

    def test_embed_uses_mock_when_provider_mock(self):
        """embed() should use mock when provider is mock."""
        config = ProviderConfig(provider="mock", model="mock-model", temperature=0.0, max_tokens=10)
        vec = embed("test", config=config, dimension=1536)
        assert len(vec) == 1536

    def test_embed_respects_dimension_override(self):
        """embed() should respect explicit dimension parameter."""
        config = ProviderConfig(provider="mock", model="mock-model", temperature=0.0, max_tokens=10)
        vec = embed("test", config=config, dimension=384)
        assert len(vec) == 384

    def test_embed_uses_default_dimension(self):
        """embed() should use default dimension when not specified."""
        config = ProviderConfig(provider="mock", model="mock-model", temperature=0.0, max_tokens=10)
        vec = embed("test", config=config)  # No dimension specified
        # Should use DEFAULT_EMBEDDING_DIMENSION from settings (1536)
        assert len(vec) == Settings().EMBEDDING_DIMENSION

    def test_embed_validates_dimension(self):
        """embed() should validate dimension."""
        config = ProviderConfig(provider="mock", model="mock-model", temperature=0.0, max_tokens=10)
        with pytest.raises(Exception):  # ProviderConfigError
            embed("test", config=config, dimension=0)
        with pytest.raises(Exception):
            embed("test", config=config, dimension=9000)


class TestEmbeddingConfiguration:
    """Test embedding configuration."""

    def test_get_config_returns_provider_config(self):
        """get_config() should return ProviderConfig."""
        config = get_config()
        assert isinstance(config, ProviderConfig)
        assert hasattr(config, "provider")
        assert hasattr(config, "model")

    def test_settings_embedding_dimension(self):
        """Settings should have EMBEDDING_DIMENSION."""
        settings = Settings()
        assert hasattr(settings, "EMBEDDING_DIMENSION")
        assert settings.EMBEDDING_DIMENSION > 0
        assert settings.EMBEDDING_DIMENSION <= 8192

    def test_default_embedding_model(self):
        """Default embedding model should be set."""
        from app.modules.ai.embedding import DEFAULT_EMBEDDING_MODEL
        assert DEFAULT_EMBEDDING_MODEL is not None
        assert isinstance(DEFAULT_EMBEDDING_MODEL, str)


class TestEmbeddingSimilarity:
    """Test cosine similarity properties of embeddings."""

    def test_identical_texts_have_similarity_one(self):
        """Identical texts should have cosine similarity 1.0."""
        import math
        vec1 = _mock_embedding("same text", 1536)
        vec2 = _mock_embedding("same text", 1536)
        dot = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        sim = dot / (norm1 * norm2)
        assert abs(sim - 1.0) < 1e-6

    def test_different_texts_have_lower_similarity(self):
        """Different texts should have similarity < 1.0."""
        import math
        vec1 = _mock_embedding("Python programming", 1536)
        vec2 = _mock_embedding("JavaScript development", 1536)
        dot = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        sim = dot / (norm1 * norm2)
        assert sim < 1.0

    def test_embedding_is_deterministic_hash_based(self):
        """Mock embedding is hash-based, not semantic."""
        import math
        def cosine_sim(v1, v2):
            dot = sum(a * b for a, b in zip(v1, v2))
            n1 = math.sqrt(sum(a * a for a in v1))
            n2 = math.sqrt(sum(b * b for b in v2))
            return dot / (n1 * n2)

        # Mock embeddings are deterministic hash-based, not semantic
        # Two different texts may have any similarity value
        # This test just verifies the function doesn't crash
        v1 = _mock_embedding("Python programming language", 1536)
        v2 = _mock_embedding("Python coding", 1536)
        sim = cosine_sim(v1, v2)
        assert -1.0 <= sim <= 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])