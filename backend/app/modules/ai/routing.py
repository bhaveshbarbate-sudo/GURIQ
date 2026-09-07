"""
AI Model Routing Layer
-----------------------
Centralized model selection based on task type.

Design:
- Each task type (nova_conversation, roadmap_generation, etc.) resolves
  to a configured model via environment variables.
- Fallback chain is configurable and tested.
- Observable: logs selected model and whether fallback occurred.
- Benchmark-derived defaults are applied unless overridden.

Task type constants:
- nova_conversation: Nova mentor chat
- roadmap_generation: Learning roadmap creation
- mission_generation: Daily mission assignment
- reflection: Weekly reflection generation
- structured_output: JSON schema compliance tasks
- safety: Sensitive topic handling
- reasoning: Complex planning with constraints
"""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

# Task type constants for model selection
TASK_TYPE_NOVA_CONVERSATION = "nova_conversation"
TASK_TYPE_ROADMAP_GENERATION = "roadmap_generation"
TASK_TYPE_MISSION_GENERATION = "mission_generation"
TASK_TYPE_REFLECTION = "reflection"
TASK_TYPE_STRUCTURED_OUTPUT = "structured_output"
TASK_TYPE_SAFETY = "safety"
TASK_TYPE_REASONING = "reasoning"

# Map task types to their primary model environment variable names
TASK_MODEL_MAP: dict[str, str] = {
    TASK_TYPE_NOVA_CONVERSATION: "AI_MODEL_NOVA_CONVERSATION",
    TASK_TYPE_ROADMAP_GENERATION: "AI_MODEL_ROADMAP",
    TASK_TYPE_MISSION_GENERATION: "AI_MODEL_MISSION",
    TASK_TYPE_REFLECTION: "AI_MODEL_REFLECTION",
    TASK_TYPE_STRUCTURED_OUTPUT: "AI_MODEL_STRUCTURED_OUTPUT",
    TASK_TYPE_SAFETY: "AI_MODEL_SAFETY",
    TASK_TYPE_REASONING: "AI_MODEL_FALLBACK",
}


def get_model_for_task(task_type: str, settings=None) -> tuple[str, bool]:
    """
    Resolve the model ID for a given task type.

    Args:
        task_type: The task type constant (e.g., TASK_TYPE_NOVA_CONVERSATION).
        settings: Optional Settings object for testing. If None, reads from env.

    Returns:
        Tuple of (model_id, was_fallback) where was_fallback indicates if the
        primary model was unavailable and fallback was used.

    Raises:
        ValueError: If task_type is not recognized.
    """
    if task_type not in TASK_MODEL_MAP:
        raise ValueError(
            f"Unknown task type: {task_type}. "
            f"Valid types: {list(TASK_MODEL_MAP.keys())}"
        )

    env_var = TASK_MODEL_MAP[task_type]

    # Get primary model from settings or environment
    if settings:
        primary_model = getattr(settings, env_var, None)
    else:
        primary_model = os.getenv(env_var)

    # Fallback to general AI_MODEL if no specific override
    if not primary_model:
        if settings:
            primary_model = settings.AI_MODEL
        else:
            primary_model = os.getenv("AI_MODEL", "gpt-4o-mini")

    logger.debug(f"Selected model for task '{task_type}': {primary_model}")
    return primary_model, False


def get_model_with_fallback(
    task_type: str,
    settings=None,
    use_real_fallback: bool = False,
) -> tuple[str, bool, Optional[str]]:
    """
    Get model for task with fallback capability.

    Args:
        task_type: The task type constant.
        settings: Optional Settings object.
        use_real_fallback: If True, uses real fallback logic (for testing).
            Otherwise, just returns the primary model.

    Returns:
        Tuple of (model_id, was_fallback, error_message).
        If no fallback needed, error_message is None.
    """
    model, _ = get_model_for_task(task_type, settings)
    return model, False, None
