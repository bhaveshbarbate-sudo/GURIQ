"""
Mission Prompts
---------------
Prompt fragments used by the mission generation service.

The mission prompt is appended to the Nova system prompt (built by
`app.modules.ai.nova.build_nova_system_prompt`) when the service
calls the AI provider. It instructs Nova to emit a single fenced
JSON block at the END of its reply, containing the structured
mission set.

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


# Mission generation prompt. Appended to the Nova system prompt when
# the service calls the AI provider for mission generation.
#
# Nova is told to:
# 1. Read the user's profile context (already in the system prompt).
# 2. Read the user's CURRENT ACTIVE roadmap milestones (provided in
#    the user message).
# 3. Produce a focused daily mission set that advances the user
#    toward the next milestone(s) of their roadmap.
# 4. Emit a single fenced JSON block at the END of its reply.
# 5. Use the exact field names and types listed below.
# 6. Not include any field outside the allowlist.
# 7. Not include any prose after the JSON block.
MISSION_GENERATION_PROMPT = """

Mission Generation Task:
- You are generating a focused DAILY mission set for the user
  described in the User Context above.
- The user's CURRENT ACTIVE roadmap milestones are provided in the
  user message below. Use them as the source of truth for what the
  user is working toward.
- Your job is to produce a small, focused set of missions (1 to 8)
  that the user can realistically complete in a single day and that
  advance them toward the next milestone(s) of their roadmap.
- Each mission must be:
    * Concrete and actionable (the user knows exactly what to do).
    * Tied to a specific milestone (the rationale explains which
      milestone it advances and why).
    * Appropriately scoped for the chosen difficulty.
- Mission types (use exactly one per mission):
    * "learn"            -> Read, watch, or study a specific concept.
    * "practice"         -> Apply a concept through exercises or
                            small tasks.
    * "build"            -> Create a tangible artifact (code, doc,
                            design, etc.).
    * "reflect"          -> Think about progress, blockers, or
                            insights.
    * "progress_update"  -> Update the user on their overall
                            progress (e.g., summarize what was
                            completed and what is next).
- Difficulty (use exactly one per mission):
    * "beginner"     -> Foundational, low effort, low risk.
    * "intermediate" -> Moderate effort, requires some prior
                        knowledge.
    * "advanced"     -> High effort, requires solid prior knowledge.

Output format:
- You MUST append a single fenced JSON block at the END of your reply.
- The block must be the LAST thing in your reply, with no text after it.
- Use this exact format:

```json
{
  "missions": [
    {
      "milestone_index": <integer between 1 and 8>,
      "mission_type": "<one of: learn, practice, build, reflect, progress_update>",
      "difficulty": "<one of: beginner, intermediate, advanced>",
      "title": "<short mission title>",
      "description": "<1-3 sentence description of what the user should do>",
      "rationale": "<1-2 sentence explanation of why this mission advances the milestone>"
    }
  ]
}
```

Strict rules:
- `missions` must be a non-empty list of 1 to 8 missions.
- Each mission's `milestone_index` must be an integer between 1 and
  8 (inclusive) and must reference a milestone that exists in the
  user's CURRENT ACTIVE roadmap.
- Each mission's `mission_type` must be exactly one of: "learn",
  "practice", "build", "reflect", "progress_update".
- Each mission's `difficulty` must be exactly one of: "beginner",
  "intermediate", "advanced".
- Each mission's `title` must be a string (3-120 chars).
- Each mission's `description` must be a string (10-600 chars).
- Each mission's `rationale` must be a string (10-400 chars).
- Do NOT include any field outside the allowlist above.
- Do NOT include user_id, email, password, or any internal identifier.
- Do NOT include any prose, explanation, or commentary after the
  JSON block.
- If you cannot produce a valid mission set, do NOT emit a JSON block.
"""


__all__ = [
    "MISSION_GENERATION_PROMPT",
]
