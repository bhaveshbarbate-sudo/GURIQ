"""Nova AI Evaluation Foundation (Phase 2.9c).

This module provides AI evaluation of completed mission attempts and user
reflections. It is a read-only, append-only evaluation layer that does not
mutate any other domain state.

Strict scope:
- Attempt quality evaluation
- Reflection quality evaluation
- Defensive AI output validation
- Idempotent evaluation generation
- Read-only retrieval APIs
- Failure isolation (AI failure must NOT roll back persisted lifecycle state)
"""

__all__ = [
    "models",
    "schemas",
    "prompts",
    "persistence",
    "service",
    "integration",
    "router",
]
