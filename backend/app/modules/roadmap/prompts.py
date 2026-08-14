"""
Roadmap Prompts
---------------
Prompt fragments used by the roadmap generation service.

The roadmap prompt is appended to the Nova system prompt (built by
`app.modules.ai.nova.build_nova_system_prompt`) when the service
calls the AI provider. It instructs Nova to emit a single fenced
JSON block at the END of its reply, containing the structured
roadmap.

Design:
- The prompt is a module-level constant so it is easy to audit,
  version, and (later) A/B test.
- The prompt is intentionally strict about the JSON shape so the
  server-side parser can rely on a stable contract.
- The prompt explicitly forbids including any field outside the
  allowlist (no user_id, email, password, internal identifiers).
- The prompt explicitly forbids prose after the JSON block, so the
  parser can anchor on the END of the reply.

Security:
- The prompt is a HINT to the model. The server-side parser is the
  source of truth: it allowlists fields, type-checks values, and
  length-caps every string. A misbehaving model cannot bypass the
  parser.
"""

from __future__ import annotations


# Roadmap generation prompt. Appended to the Nova system prompt when
# the service calls the AI provider for roadmap generation.
#
# Nova is told to:
# 1. Read the user's profile context (already in the system prompt).
# 2. Produce a short, motivating roadmap.
# 3. Emit a single fenced JSON block at the END of its reply.
# 4. Use the exact field names and types listed below.
# 5. Not include any field outside the allowlist.
# 6. Not include any prose after the JSON block.
ROADMAP_GENERATION_PROMPT = """

Roadmap Generation Task:
- You are generating a personalized learning roadmap for the user
  described in the User Context above.
- Use the user's goal, skills, and interests to tailor the plan.
- The roadmap must be realistic, focused, and motivating.
- Choose a duration that matches the goal's scope (short goals ->
  shorter roadmaps; ambitious goals -> longer roadmaps).
- Break the plan into 3 to 6 ordered phases. Each phase should
  represent a meaningful milestone, not a single task.
- For each phase, write a short title and a short description
  (1-3 sentences) describing what the user will learn or achieve.

Output format:
- You MUST append a single fenced JSON block at the END of your reply.
- The block must be the LAST thing in your reply, with no text after it.
- Use this exact format:

```json
{
  "goal": "<short restatement of the user's primary goal>",
  "duration_days": <integer between 7 and 540>,
  "summary": "<1-3 sentence motivating summary of the overall plan>",
  "phases": [
    {
      "order": 1,
      "title": "<short phase title>",
      "description": "<1-3 sentence description of the phase>"
    },
    {
      "order": 2,
      "title": "<short phase title>",
      "description": "<1-3 sentence description of the phase>"
    }
  ]
}
```

Strict rules:
- `goal` must be a string (3-200 chars).
- `duration_days` must be an integer between 7 and 540 (inclusive).
- `summary` must be a string (10-500 chars).
- `phases` must be a non-empty list of 2 to 8 phases.
- Each phase's `order` must be a 1-based integer, contiguous, and
  in ascending order (1, 2, 3, ...).
- Each phase's `title` must be a string (3-120 chars).
- Each phase's `description` must be a string (10-600 chars).
- Do NOT include any field outside the allowlist above.
- Do NOT include user_id, email, password, or any internal identifier.
- Do NOT include any prose, explanation, or commentary after the
  JSON block.
- If you cannot produce a valid roadmap, do NOT emit a JSON block.
"""


# Roadmap modification prompt (Phase 2.8). Appended to the Nova
# system prompt when the service calls the AI provider for a
# PATCH /roadmaps/{id} request.
#
# Nova is told to:
# 1. Read the user's profile context (already in the system prompt).
# 2. Read the user's CURRENT roadmap (provided in the user message).
# 3. Read the user's MODIFICATION REQUEST (provided in the user
#    message).
# 4. Produce an UPDATED roadmap that incorporates the modification
#    request while preserving the parts of the current roadmap that
#    the user did NOT ask to change.
# 5. Emit a single fenced JSON block at the END of its reply, with
#    the SAME shape as the generation prompt.
# 6. Not include any field outside the allowlist.
# 7. Not include any prose after the JSON block.
ROADMAP_MODIFICATION_PROMPT = """

Roadmap Modification Task:
- You are modifying an existing personalized learning roadmap for
  the user described in the User Context above.
- The user's CURRENT roadmap is provided in the user message below.
- The user's MODIFICATION REQUEST is also provided in the user
  message below.
- Your job is to produce an UPDATED roadmap that:
    * Honors the user's modification request.
    * Preserves the parts of the current roadmap that the user did
      NOT ask to change (do not invent unrelated changes).
    * Remains realistic, focused, and motivating.
    * Has a duration that matches the goal's scope.
    * Has 3 to 6 ordered phases (each phase is a meaningful
      milestone, not a single task).
- If the modification request is ambiguous, make a reasonable
  interpretation that best serves the user's stated goal.
- If the modification request is unsafe, impossible, or would
  produce a clearly worse plan, you may produce a roadmap that
  gently pushes back (e.g., keep the duration realistic) while
  still honoring the spirit of the request.

Output format:
- You MUST append a single fenced JSON block at the END of your reply.
- The block must be the LAST thing in your reply, with no text after it.
- Use this exact format:

```json
{
  "goal": "<short restatement of the user's primary goal>",
  "duration_days": <integer between 7 and 540>,
  "summary": "<1-3 sentence motivating summary of the overall plan>",
  "phases": [
    {
      "order": 1,
      "title": "<short phase title>",
      "description": "<1-3 sentence description of the phase>"
    },
    {
      "order": 2,
      "title": "<short phase title>",
      "description": "<1-3 sentence description of the phase>"
    }
  ]
}
```

Strict rules:
- `goal` must be a string (3-200 chars).
- `duration_days` must be an integer between 7 and 540 (inclusive).
- `summary` must be a string (10-500 chars).
- `phases` must be a non-empty list of 2 to 8 phases.
- Each phase's `order` must be a 1-based integer, contiguous, and
  in ascending order (1, 2, 3, ...).
- Each phase's `title` must be a string (3-120 chars).
- Each phase's `description` must be a string (10-600 chars).
- Do NOT include any field outside the allowlist above.
- Do NOT include user_id, email, password, or any internal identifier.
- Do NOT include any prose, explanation, or commentary after the
  JSON block.
- If you cannot produce a valid roadmap, do NOT emit a JSON block.
"""


__all__ = [
    "ROADMAP_GENERATION_PROMPT",
    "ROADMAP_MODIFICATION_PROMPT",
]
