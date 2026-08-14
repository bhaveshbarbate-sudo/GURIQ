#!/usr/bin/env python3
"""Append Phase 2.9b section to Phase_Roadmap.md."""
import sys

path = 'docs/Phase_Roadmap.md'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

if 'Phase 2.9b' in content:
    print('SKIP: already contains Phase 2.9b')
    sys.exit(0)

marker = '# End of Document'
if marker not in content:
    print('ERROR: marker not found')
    sys.exit(1)

phase29b = '''---

# Phase 2.9b — Mission Lifecycle Foundation

**STATUS: COMPLETE**

Phase 2.9b builds on the Mission System Foundation (Phase 2.9a) by introducing the **Mission Lifecycle Foundation**: the persistence, validation, and API boundary for tracking user action and lifecycle state.

The lifecycle becomes:

```
Mission
  -> Attempt
  -> Completion
  -> Reflection
```

Phase 2.9b is responsible for **tracking user action and lifecycle state**. It is **NOT** responsible for evaluating the quality of the user's work. AI/Nova reflection evaluation is explicitly out of scope.

## Implemented

- MissionAttempt foundation (data model + persistence)
- Reflection foundation (data model + persistence)
- Mission completion (idempotent)
- Attempt lifecycle state (started / completed / abandoned)
- Reflection persistence (validated, ownership-checked)
- Authentication (JWT Bearer via get_current_user)
- Ownership isolation (ownership-or-existence pattern, 404 for foreign)
- Idempotency / state safety (re-completion is a no-op)
- Backend API boundary (POST /missions/{id}/complete, POST /missions/{id}/reflection)
- Verification (38 tests, all passing)

## Deferred Features

- Nova reflection evaluation / AI evaluation of reflection quality
- Growth score updates
- XP, streaks, achievements
- Weekly reviews
- Gamification
- Frontend UI
- Notifications
- Mission recommendation improvements
- New AI provider functionality

## MissionAttempt Data Model

A `MissionAttempt` is a single lifecycle record for a user's interaction with a mission.

Fields:

- `id` — primary key
- `user_id` — owning user (foreign key)
- `mission_id` — source mission (foreign key)
- `status` — one of `started`, `completed`, `abandoned`
- `started_at` — timestamp when the attempt was created
- `completed_at` — timestamp when the mission was completed (nullable)
- `abandoned_at` — timestamp when the mission was abandoned (nullable)
- `metadata_json` — JSONB column for extensible per-attempt metadata
- `created_at`, `updated_at` — timestamps

## Reflection Data Model

A `Reflection` is a user-authored text record attached to a `MissionAttempt`.

Fields:

- `id` — primary key
- `user_id` — owning user (foreign key)
- `mission_id` — source mission (foreign key)
- `attempt_id` — source mission attempt (foreign key)
- `content` — user-authored reflection text (1–4000 characters)
- `metadata_json` — JSONB column for extensible per-reflection metadata
- `created_at`, `updated_at` — timestamps

## Lifecycle Behavior

1. **Completion** — `POST /api/v1/missions/{id}/complete` marks the mission as completed and creates a `MissionAttempt` row with `status='completed'`. If an attempt already exists, the existing attempt is reused (idempotent). The mission's `is_completed` flag is set to `True`.
2. **Reflection** — `POST /api/v1/missions/{id}/reflection` persists a `Reflection` row attached to the most recent `MissionAttempt` for the mission. If no attempt exists, the request is rejected with `422 Unprocessable Entity`.

## API Boundary

- `POST /api/v1/missions/{mission_id}/complete` — Mark a mission as completed. Returns `200 OK`. Idempotent.
- `POST /api/v1/missions/{mission_id}/reflection` — Persist a user-authored reflection. Returns `201 Created`. Requires a prior attempt.

## Ownership and Error Mapping

- All lifecycle reads and writes are scoped to the authenticated user.
- Foreign or nonexistent mission -> `404 Not Found` (no information leakage).
- Reflection without prior attempt -> `422 Unprocessable Entity`.
- Persistence failures -> `503 Service Unavailable`.
- Validation failures (empty / too long / non-string content) -> `422 Unprocessable Entity`.

## Idempotency

Mission completion is idempotent. Calling `POST /api/v1/missions/{id}/complete` multiple times on the same mission returns the same attempt without creating duplicates.

## Response Safety

The HTTP boundary uses Pydantic response models that exclude internal fields:

- `MissionAttemptResponse` — excludes `user_id`, `metadata_json`
- `ReflectionResponse` — excludes `user_id`, `metadata_json`
- `MissionCompleteResponse` — wraps the mission and the attempt
- `MissionReflectionResponse` — wraps the reflection

## Architectural Invariants

- The lifecycle module is self-contained and does not modify the roadmap module.
- The lifecycle module does not call the AI provider layer (no Nova reflection evaluation).
- The lifecycle module does not schedule background jobs.
- The lifecycle module does not log sensitive user content.
- The lifecycle module does not expose internal fields at the HTTP boundary.

## Verification

Phase 2.9b is verified by `backend/_verify_phase29b.py` (38 tests, all passing). The full regression suite (Phase 2.9a, 2.8, 2.7, 2.6, 2.5, 2.4.2, 2.4.1) is preserved (282/282 tests passing). Phase 2.1, 2.2, and 2.3 verification scripts have a pre-existing SQLite/JSONB compatibility issue that is unrelated to Phase 2.9b.

---

# End of Document'''

new_content = content.replace(marker, phase29b, 1)
with open(path, 'w', encoding='utf-8') as f:
    f.write(new_content)
print(f'OK: Phase_Roadmap.md updated ({len(content)} -> {len(new_content)} chars)')
