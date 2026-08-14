#!/usr/bin/env python3
"""Append Mission Lifecycle endpoint details to API_Architecture.md."""
import sys

path = 'docs/API_Architecture.md'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

if 'Phase 2.9b — Mission Lifecycle Endpoints' in content:
    print('SKIP: already contains Phase 2.9b section')
    sys.exit(0)

marker = '# 13. Progress API Architecture'
if marker not in content:
    print('ERROR: marker not found')
    sys.exit(1)

endpoints = '''---

## Phase 2.9b — Mission Lifecycle Endpoints

The following endpoints implement the Mission Lifecycle Foundation. They are responsible for tracking user action and lifecycle state. They do **NOT** evaluate the quality of the user's work.

### Complete Mission

```
POST /api/v1/missions/{mission_id}/complete
```

**Authentication:** Required (JWT Bearer via `get_current_user`).

**Ownership:** The mission must belong to the authenticated user. If the mission does not exist OR does not belong to the user, the endpoint returns `404 Not Found` (ownership-or-existence pattern; no information leakage).

**Request Contract:** No request body required.

**Response Behavior:**

- `200 OK` — Mission marked as completed. Returns the mission and the attempt.
- The mission's `is_completed` flag is set to `True`.
- A `MissionAttempt` row is created with `status='completed'` and `completed_at` set to the current timestamp.
- If an attempt already exists for the mission, the existing attempt is reused (idempotent).

**Status Codes:**

- `200 OK` — Success.
- `401 Unauthorized` — Missing or invalid authentication.
- `404 Not Found` — Mission does not exist or does not belong to the user.
- `503 Service Unavailable` — Persistence failure.

**Error Behavior:** Domain errors are translated to safe HTTP responses. No SQLAlchemy or provider internals are leaked.

**Security Constraints:**

- Authentication is mandatory.
- Ownership is enforced at the persistence layer.
- The endpoint does not accept any client-supplied mission structure.
- The endpoint does not call the AI provider layer.

---

### Submit Reflection

```
POST /api/v1/missions/{mission_id}/reflection
```

**Authentication:** Required (JWT Bearer via `get_current_user`).

**Ownership:** The mission must belong to the authenticated user. If the mission does not exist OR does not belong to the user, the endpoint returns `404 Not Found`.

**Request Contract:**

```json
{
  "content": "string (1-4000 characters, required)"
}
```

**Response Behavior:**

- `201 Created` — Reflection persisted. Returns the reflection.
- The reflection is attached to the most recent `MissionAttempt` for the mission.
- If no attempt exists for the mission, the request is rejected with `422 Unprocessable Entity` (the user must complete the mission before reflecting on it).

**Status Codes:**

- `201 Created` — Success.
- `401 Unauthorized` — Missing or invalid authentication.
- `404 Not Found` — Mission does not exist or does not belong to the user.
- `422 Unprocessable Entity` — No prior attempt exists, or content is empty / too long / non-string.
- `503 Service Unavailable` — Persistence failure.

**Error Behavior:** Domain errors are translated to safe HTTP responses. No SQLAlchemy or provider internals are leaked.

**Security Constraints:**

- Authentication is mandatory.
- Ownership is enforced at the persistence layer.
- The endpoint does not call the AI provider layer (no Nova reflection evaluation).
- The endpoint does not log sensitive user content.
- The response excludes internal fields (`user_id`, `metadata_json`).

---

### Response Convention

All endpoints follow the standard API response convention:

```json
{
  "success": true,
  "data": { ... }
}
```

Error responses:

```json
{
  "success": false,
  "error": {
    "code": "...",
    "message": "..."
  }
}
```

---

'''

new_content = content.replace(marker, endpoints + marker, 1)
with open(path, 'w', encoding='utf-8') as f:
    f.write(new_content)
print(f'OK: API_Architecture.md updated ({len(content)} -> {len(new_content)} chars)')
