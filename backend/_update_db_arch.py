"""
Update docs/Database_Architecture.md with Phase 2.9b documentation.

This script:
- Adds a new section "Phase 2.9b — Mission Lifecycle Tables" before
  section 35 (AI Evaluation System).
- Documents the actual implemented columns of `mission_attempts` and
  `reflections` tables (source of truth: backend/app/modules/missions/models.py).
- Preserves the existing sections 32 and 34 (which describe the
  conceptual design) and adds a clearly-marked Phase 2.9b section
  that documents the IMPLEMENTED schema.
- Does NOT delete or rewrite existing content.
- Does NOT modify unrelated sections.
"""

import os
import sys

DOC_PATH = r"c:\Users\bhave\GURIQ\docs\Database_Architecture.md"

# Marker: insert before "# 35. AI Evaluation System"
INSERT_BEFORE_MARKER = "# 35. AI Evaluation System"

# Marker: detect if already inserted (idempotent)
ALREADY_INSERTED_MARKER = "## Phase 2.9b — Mission Lifecycle Tables (Implemented Schema)"

NEW_SECTION = """# Phase 2.9b — Mission Lifecycle Tables (Implemented Schema)

> **Status:** Phase 2.9b — Mission Lifecycle Foundation is COMPLETE.
>
> This section documents the **implemented** schema for the
> `mission_attempts` and `reflections` tables as of Phase 2.9b.
> The conceptual design described in sections 32 and 34 above
> remains valid; this section is the authoritative reference for
> the columns, types, and relationships that are actually
> persisted by the backend.

---

## Phase 2.9b.1 Purpose

Phase 2.9b introduces the persistence foundation for the mission
lifecycle:

```
Mission → Attempt → Completion → Reflection
```

Phase 2.9b is responsible for:

- Tracking user action and lifecycle state.
- Persisting mission attempts.
- Persisting user-authored reflections.
- Enforcing authentication and ownership boundaries.
- Enforcing idempotency and state safety.

Phase 2.9b is **NOT** responsible for:

- Evaluating the quality of the user's work.
- Nova reflection evaluation.
- AI evaluation, growth score, XP, streaks, achievements, weekly
  reviews, or gamification.

---

## Phase 2.9b.2 Relationships

The Phase 2.9b tables extend the existing Execution Domain
relationships documented in section 5:

```
MISSION ||--o{ MISSION_ATTEMPT : tracks
MISSION_ATTEMPT ||--o{ REFLECTION : includes
```

- A `Mission` has zero or more `MissionAttempt` rows.
- A `MissionAttempt` has zero or more `Reflection` rows.
- A `Reflection` always belongs to exactly one `MissionAttempt`
  and exactly one `Mission`.

---

## Phase 2.9b.3 `mission_attempts` Table (Implemented)

The `mission_attempts` table persists a single attempt by the user
to complete a `Mission`. It tracks the lifecycle state of the
mission for the user.

### Columns

| Column          | Type           | Nullable | Default                  | Notes                                                                 |
|-----------------|----------------|----------|--------------------------|-----------------------------------------------------------------------|
| `id`            | INTEGER (PK)   | NO       | (auto)                   | Primary key.                                                          |
| `user_id`       | INTEGER (FK)   | NO       | —                        | FK → `users.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.     |
| `mission_id`    | INTEGER (FK)   | NO       | —                        | FK → `missions.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.  |
| `status`        | VARCHAR(32)    | NO       | `'started'`              | One of `'started'`, `'completed'`, `'abandoned'`. Exposed to clients. |
| `started_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the attempt was started (UTC). Exposed to clients.               |
| `completed_at`  | TIMESTAMP      | YES      | NULL                     | When the attempt was completed (UTC). NULL while in progress.         |
| `abandoned_at`  | TIMESTAMP      | YES      | NULL                     | When the attempt was abandoned (UTC). NULL while in progress.         |
| `metadata_json` | JSONB          | NO       | `{{}}`                   | Future extensibility. Currently always an empty dict. NEVER exposed.  |
| `created_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was created (UTC). Exposed to clients.                   |
| `updated_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was last updated (UTC). Exposed to clients.              |

### Indexes

- Primary key index on `id`.
- Index on `user_id` (ownership queries).
- Index on `mission_id` (mission-scoped queries).

### Foreign Keys

- `user_id` → `users.id` (ON DELETE CASCADE).
- `mission_id` → `missions.id` (ON DELETE CASCADE).

### ORM Relationships

- `Mission.attempts` → 1:N with `MissionAttempt` (cascade
  `all, delete-orphan`).
- `MissionAttempt.mission` → N:1 with `Mission`.
- `MissionAttempt.user` → N:1 with `User`.
- `MissionAttempt.reflections` → 1:N with `Reflection` (cascade
  `all, delete-orphan`).

### Status Lifecycle

```
started → completed
started → abandoned
```

- `started` is the initial state when an attempt is created.
- `completed` is set by the completion endpoint
  (`POST /api/v1/missions/{mission_id}/complete`).
- `abandoned` is reserved for future use; Phase 2.9b does not
  expose an abandon endpoint.

### Idempotency

The completion endpoint is idempotent: if a `MissionAttempt` for
the given `(user_id, mission_id)` already exists in the
`completed` state, the endpoint returns the existing attempt
without creating a new row or mutating state.

---

## Phase 2.9b.4 `reflections` Table (Implemented)

The `reflections` table persists a user-authored reflection
attached to a `MissionAttempt`.

### Columns

| Column          | Type           | Nullable | Default                  | Notes                                                                 |
|-----------------|----------------|----------|--------------------------|-----------------------------------------------------------------------|
| `id`            | INTEGER (PK)   | NO       | (auto)                   | Primary key.                                                          |
| `user_id`       | INTEGER (FK)   | NO       | —                        | FK → `users.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.     |
| `mission_id`    | INTEGER (FK)   | NO       | —                        | FK → `missions.id` (ON DELETE CASCADE). Server-owned. NEVER exposed.  |
| `attempt_id`    | INTEGER (FK)   | NO       | —                        | FK → `mission_attempts.id` (ON DELETE CASCADE). Server-owned.         |
| `content`       | TEXT           | NO       | —                        | User-authored reflection text. Exposed to clients.                    |
| `metadata_json` | JSONB          | NO       | `{{}}`                   | Future extensibility. Currently always an empty dict. NEVER exposed.  |
| `created_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was created (UTC). Exposed to clients.                   |
| `updated_at`    | TIMESTAMP      | NO       | `datetime.utcnow`        | When the row was last updated (UTC). Exposed to clients.              |

### Indexes

- Primary key index on `id`.
- Index on `user_id` (ownership queries).
- Index on `mission_id` (mission-scoped queries).

### Foreign Keys

- `user_id` → `users.id` (ON DELETE CASCADE).
- `mission_id` → `missions.id` (ON DELETE CASCADE).
- `attempt_id` → `mission_attempts.id` (ON DELETE CASCADE).

### ORM Relationships

- `MissionAttempt.reflections` → 1:N with `Reflection` (cascade
  `all, delete-orphan`).
- `Reflection.attempt` → N:1 with `MissionAttempt`.
- `Reflection.mission` → N:1 with `Mission`.
- `Reflection.user` → N:1 with `User`.

### Content Constraints

- `content` is required (NOT NULL).
- `content` length is bounded by the Pydantic schema
  (`MIN_REFLECTION_LEN = 1`, `MAX_REFLECTION_LEN = 4000`).
- Phase 2.9b does NOT evaluate the quality of `content`.

---

## Phase 2.9b.5 Ownership and Security

- `user_id` is the server-owned ownership field. The client can
  NEVER supply or modify it. It is always derived from the
  authenticated `User` via the `get_current_user` dependency.
- `mission_id` and `attempt_id` are server-resolved from the URL
  path and ownership-checked before any read or write.
- A nonexistent or foreign-owned `mission_id` returns 404 (not
  403) to avoid leaking the existence of other users' resources.
- Domain errors are translated to safe HTTP responses; no
  SQLAlchemy or provider internals are leaked to clients.

---

## Phase 2.9b.6 Production vs. Verification Schema

- **Production (PostgreSQL):** `metadata_json` is a native
  `JSONB` column. All other columns use their declared types.
- **Verification (SQLite in-memory):** The verification scripts
  install a JSONB compilation shim so that the same SQLAlchemy
  model definitions can be exercised against SQLite. This shim
  is **only** used by `_verify_phase29b.py` and earlier
  verification scripts; it is NOT part of the production schema.

---

## Phase 2.9b.7 Deferred Features

The following are explicitly OUT OF SCOPE for Phase 2.9b and are
deferred to later phases:

- Nova reflection evaluation.
- AI evaluation of attempts or reflections.
- Growth score, XP, streaks, achievements, weekly reviews.
- Gamification.
- Frontend UI for completion or reflection.
- Notifications.
- Mission recommendation improvements.
- New AI provider functionality.
- `abandoned` state transition endpoint (the column exists but
  no endpoint mutates it in Phase 2.9b).

---

"""


def main() -> int:
    if not os.path.exists(DOC_PATH):
        print(f"ERROR: not found: {DOC_PATH}")
        return 1

    with open(DOC_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if ALREADY_INSERTED_MARKER in content:
        print("OK: Database_Architecture.md already contains Phase 2.9b section (no changes).")
        return 0

    if INSERT_BEFORE_MARKER not in content:
        print(f"ERROR: marker not found: {INSERT_BEFORE_MARKER!r}")
        return 1

    new_content = content.replace(
        INSERT_BEFORE_MARKER,
        NEW_SECTION + INSERT_BEFORE_MARKER,
        1,
    )

    if new_content == content:
        print("ERROR: replace produced no change (marker matched but content unchanged).")
        return 1

    with open(DOC_PATH, "w", encoding="utf-8") as f:
        f.write(new_content)

    before = len(content)
    after = len(new_content)
    print(f"OK: Database_Architecture.md updated ({before} -> {after} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
