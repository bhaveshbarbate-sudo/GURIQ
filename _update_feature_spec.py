#!/usr/bin/env python3
"""Append Mission Lifecycle section to Feature_Specification.md."""
import sys

path = 'docs/Feature_Specification.md'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

if 'Mission Lifecycle' in content:
    print('SKIP: already contains Mission Lifecycle')
    sys.exit(0)

marker = '# 14. Growth Score System'
if marker not in content:
    print('ERROR: marker not found')
    sys.exit(1)

lifecycle = '''---

## Mission Lifecycle (Phase 2.9b)

The mission lifecycle tracks user action and lifecycle state. It is **NOT** responsible for evaluating the quality of the user's work.

The lifecycle is:

```
Mission
  -> Attempt
  -> Completion
  -> Reflection
```

### Mission Attempt

- Tracks user interaction with a mission.
- Belongs to the authenticated user.
- Associated with a single mission.
- Has a lifecycle status: `started`, `completed`, or `abandoned`.
- Created automatically when the user completes a mission.

### Completion

- Marks the mission as completed.
- Records the completion state and timestamp on the attempt.
- Sets the mission's `is_completed` flag to `True`.
- Repeated completion is handled deterministically (idempotent): re-completing a completed mission returns the existing attempt without creating a duplicate.

### Reflection

- Submitted by the authenticated user.
- Associated with the relevant mission and the most recent attempt.
- Validated before persistence (content must be a non-empty string, 1–4000 characters).
- Stored without AI evaluation in this phase.

**Phase 2.9b does NOT evaluate reflection quality.** Nova reflection evaluation is explicitly deferred to a later phase.

### Lifecycle Constraints

- A reflection can only be submitted for a mission that has been attempted.
- All lifecycle operations are scoped to the authenticated user.
- Foreign or nonexistent missions are rejected with `404 Not Found` (no information leakage).
- Reflection without a prior attempt is rejected with `422 Unprocessable Entity`.

---

'''

new_content = content.replace(marker, lifecycle + marker, 1)
with open(path, 'w', encoding='utf-8') as f:
    f.write(new_content)
print(f'OK: Feature_Specification.md updated ({len(content)} -> {len(new_content)} chars)')
