"""
AI Module
---------
Foundation for the GURIQ AI / Nova system.

This module provides:
- Provider routing abstraction (LiteLLM-based, with a mock fallback).
- Nova system prompt and persona.
- In-memory conversation memory (foundation; will move to DB later).
- User context loading for personalized AI responses.
- Reasoning layer for prompt assembly.
- Service-layer orchestration.
- API endpoints under /api/v1/ai/.
- Token usage tracking for LLM requests.

This phase establishes the architecture. It does NOT make live calls
to external AI providers by default — the mock provider is used unless
explicitly configured otherwise.
"""

from .models import TokenUsage

__all__ = ["TokenUsage"]

