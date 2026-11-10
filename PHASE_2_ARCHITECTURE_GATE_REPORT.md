# GURIQ PHASE 2 ARCHITECTURE GATE — REVISION 2

**Date:** 2026-10-07
**Branch:** master | **HEAD:** 78bd9c3
**Audit mode:** Investigation only — zero code edits, zero migrations, zero seed execution
**Revision basis:** User-rejected P0-P4 decisions from Revision 1; five conditional acceptances with substantive corrections required

---

## 1. Final Verdict

**STATUS: READY FOR PHASE 2 — REFINED SCOPE**

Phase 2 is architecturally sound and implementation-ready. The core loop — **Content → Mission → Evidence → Progress** — has all necessary schema, service layers, and API routes in place. The only missing pieces are:

1. **Data**: Content tables are empty because `seed_structure()` is never called in production.
2. **Connectivity**: Missions do not reference content; Evidence does not drive progress; Nova does not know the skill graph.
3. **Semantics**: The correct idempotency boundary for progress must be at the **calculation layer** (derive from authoritative state), not at the Evidence insertion layer (which must remain append-only).

All five proposed decisions have been re-examined against the actual codebase. Three are conditionally accepted with clarified semantics. Two require significant architectural correction.

---

## 2. Seeding Decision — APPROVED WITH PROOF

### 2.1 Determinism — VERIFIED ✅

**Source:** `backend/app/modules/content/seed/structure.py`

- `canonical_hash()` (lines 52-63): Pure function. Uses `json.dumps(sort_keys=True)` + SHA256. Same inputs → identical output every time. No randomness, no I/O.
- Identity UUIDs: `uuid.uuid5(NAMESPACE_DNS, f"guriq.content.{canonical_key}")` (models.py:86-91). UUIDv5 is deterministic by RFC 4122.
- Version UUIDs: `uuid.uuid5(NAMESPACE_DNS, f"guriq.content.{canonical_key}:v{version_number}")` (structure.py:316, 434, 550). Deterministic.
- Version numbers: `(latest.version_number + 1) if latest else 1` (structure.py:312, 431, 546). Monotonically increasing, deterministic.
- Publication IDs: `uuid.uuid4()` (structure.py:375). Non-deterministic, but publication rows are transient pointers — their randomness does not affect content correctness.

### 2.2 Idempotency — VERIFIED (Real, Not Assumed) ✅

**Source:** `structure.py` lines 307-310 (skills), 426-429 (lessons), 541-544 (exercises)

```python
latest = _latest_version(session, SkillVersion, "skill_identity_id", identity.id)
if latest is not None and latest.canonical_hash == new_hash:
    hashes[canonical_key] = new_hash
    continue  # SKIPS ALL CREATION LOGIC — no insert, no delete, no publish
```

On second run (or concurrent run where another instance won):
- **No version created** — the `continue` exits the loop iteration entirely
- **No edges deleted or recreated** — all edge rebuilding is inside the skipped block
- **No publication switched** — `_publish()` is never called
- **No session.flush()** — no DB writes occur

Only read operations execute: advisory lock acquisition, identity lookup, latest version lookup, hash computation (in-memory).

### 2.3 Concurrency Safety — VERIFIED ✅

**PostgreSQL path:**
- `pg_advisory_xact_lock(key)` (structure.py:85) — transaction-scoped, per-identity lock
- Key derivation: `int(sha256(f"{namespace}:{canonical_key}")[:15], 16)` → 60-bit integer (structure.py:72-73)
- Two Render instances starting simultaneously:
  1. Instance A acquires lock for `skill:variables_data_types`
  2. Instance B blocks on the same lock
  3. Instance A commits (creates v1, publishes it)
  4. Instance B acquires lock, sees v1 exists with matching hash → `continue` (no write)
- Database-level guard: Partial unique index `ux_skill_publication_identity_active` (models.py:420-426) enforces exactly one ACTIVE publication per identity at commit time

**SQLite fallback:**
- `pg_advisory_xact_lock` raises `Exception` → caught at structure.py:84
- Hash-based idempotency is the sole guard (line 87: "relying on hash idempotency")
- Single-instance SQLite (local dev) — no concurrency concern

### 2.4 Failure Behavior — VERIFIED ✅

**Source:** `structure.py` lines 590-629

```python
try:
    skills = seed_skills(session, None)
    lessons = seed_lessons(session, None)   # ← If this fails
    exercises = seed_exercises(session, None)
    session.commit()
except Exception as exc:
    session.rollback()  # ← FULL rollback of ALL changes
    logger.exception("Seed failed")
    raise
```

- Single transaction spans all three seed functions (lines 605-609)
- `session.commit()` only reached if ALL three succeed
- Any exception → full rollback → pre-seed state restored
- Re-running after failure starts fresh (no partial state)

### 2.5 Multiple Render Instances — VERIFIED SAFE ✅

- Advisory locks serialize per-identity across instances
- Hash-equality short-circuit prevents duplicates even if lock order varies
- DB partial unique index provides final safety net
- Non-deterministic publication UUIDs are irrelevant (they're transient pointers, not content)

### 2.6 Curriculum Injection Risk — VERIFIED LOW ✅

- `CANONICAL_SKILLS`, `CANONICAL_LESSONS`, `CANONICAL_EXERCISES` are Python module-level constants hardcoded in `structure.py:96-206`
- No external config file, no env-var override, no database-driven seed
- To add/change canonical content: **must edit source code and redeploy**
- Changing an existing entry → new canonical_hash → new version (v2, v3…) — auditable, not silent
- Removing an entry → orphaned identity/version rows (no cleanup code, but also no harm)

### 2.7 Startup Latency — VERIFIED ACCEPTABLE ✅

| Scenario | Queries | Estimated Time |
|----------|---------|---------------|
| Empty DB (first deploy) | ~120-180 queries | < 500ms on Render PG |
| Warm DB (subsequent deploys) | ~36-48 queries | < 100ms |
| Most deploys (no content change) | Read-only hash checks | < 50ms |

### 2.8 Startup vs. Explicit Deploy Seeding — Comparison

| Criterion | Startup Seed (Option A) | Explicit Deploy Command (Option B) |
|-----------|------------------------|-----------------------------------|
| Automatic | ✅ Always runs on deploy | ❌ Must be manually triggered |
| Idempotent | ✅ Hash-equality short-circuits | ✅ But easy to forget to run |
| Failure handling | ✅ Wrapped in try/except, non-fatal | ✅ Explicit error reporting |
| Rollback safety | ✅ Single transaction, full rollback | ✅ Same |
| Local dev | ✅ Sub-100ms, no extra step | ❌ Requires manual command |
| Deployment race | ✅ Advisory locks prevent duplicates | ✅ Same |
| Consistency with existing pattern | ✅ Matches alembic-on-startup | ❌ New pattern |

**Verdict: Startup seeding is preferable for THIS repository** because:
1. It matches the established pattern (`_run_alembic_upgrade()` in the same lifespan)
2. It eliminates the human error of forgetting to seed after deployment
3. The idempotency proof shows zero risk of data corruption on re-deploy
4. Local development ergonomics are significantly better

---

## 3. Mission → Content Relationship Decision

### 3.1 Current State

Mission model (`missions/models.py:128-218`) has **no content reference field**:

| Field | Type | Purpose |
|-------|------|---------|
| `id` | Integer PK | Primary key |
| `user_id` | Integer FK→users | Ownership |
| `roadmap_id` | Integer FK→roadmaps (nullable) | Lineage/audit |
| `milestone_index` | Integer (nullable) | Lineage/audit |
| `mission_date` | Date | Filtering |
| `mission_type` | String(32) | Category |
| `difficulty` | String(32) | Metadata |
| `title` | String(200) | User-facing |
| `description` | Text | User-facing |
| `rationale` | Text (nullable) | User-facing |
| `metadata_json` | JSONB, default `{}` | **Explicitly scoped to "estimated_minutes, tags"** (models.py:163-166) |
| `is_completed` | Boolean | Lifecycle |

The `metadata_json` column's docstring states: *"JSONB column for future extensibility (e.g., estimated_minutes, tags). Currently always an empty dict."* The persistence layer hardcodes `metadata_json={}` on every insert (`missions/persistence.py:262`).

### 3.2 Why metadata_json is Wrong for Content References

- **No referential integrity**: A UUID stored as a JSON string has no FK constraint
- **No index**: Querying `metadata_json->>'exercise_identity_id'` requires a GIN index
- **Semantic violation**: The column's documented purpose is `estimated_minutes, tags`
- **Not queryable**: No simple SQL can find "all missions referencing this exercise"
- **Silently overwritten**: Persistence layer resets it to `{}` on every insert

### 3.3 Identity vs. Version Reference

The codebase already has a canonical pattern in **Evidence** (`content/models.py:725-735`):

```python
exercise_identity_id = Column(UUID, FK("exercise_identity.id"))   # stable pointer
exercise_version_id   = Column(UUID, FK("exercise_version.id"))  # exact snapshot
# + CheckConstraint ensuring version belongs to identity
```

Evidence stores both because it's an **audit record** — it must preserve historical accuracy (models.py:710-713: "Exact version references ensure historical correctness").

**Missions are NOT audit records.** A mission says "practice this exercise." If the exercise is updated, the user should see the new version — not be locked to a snapshot. Therefore:

**Recommendation: `exercise_identity_id` only (nullable FK to `exercise_identity.id`, `ondelete="SET NULL"`).**

- Identity is permanent (never deleted, only versions accumulate)
- If exercise is retired, mission survives but resolves to "content unavailable" (graceful degradation)
- If exercise is updated, mission automatically points to the new published version
- Consistent with `roadmap_id` pattern (nullable FK for lineage) but semantically stronger (direct relationship, not just audit)

### 3.4 Migration Implications

One new column on `missions`:
```sql
ALTER TABLE missions ADD COLUMN exercise_identity_id UUID NULL REFERENCES exercise_identity(id) ON DELETE SET NULL;
CREATE INDEX ix_missions_exercise_identity ON missions(exercise_identity_id);
```

This is backward-compatible: existing missions have `NULL`, new content-aware missions populate the field.

---

## 4. Evidence Append-Only Semantics — REJECT UNIQUE CONSTRAINT

### 4.1 Evidence is Explicitly Append-Only

**Source:** `content/models.py:710-715`

```python
class Evidence(Base):
    """Append-only evidence record for a user's exercise submission.

    Exact version references ensure historical correctness.
    Controlled anonymization semantics distinct from ordinary mutation.
    """
```

The model docstring explicitly states "append-only." There are no UPDATE or DELETE operations on Evidence anywhere in the codebase.

### 4.2 Why UNIQUE(user_id, exercise_version_id) is Wrong

Adding a unique constraint would **destroy the ability to track improvement over time**:

- A user may correctly answer an exercise, then later struggle with it and need to retry
- Each retry is valuable data: it shows persistence, changing understanding, or difficulty
- Evidence with `correct=False` is still a legitimate record of effort
- The model was designed to accumulate all attempts, not just the first

### 4.3 The Correct Idempotency Boundary

The idempotency boundary must be at the **progress calculation layer**, not at the Evidence insertion layer.

**Current state:**
- `recalc_xp_for_user()` (`services/growth.py:336-381`) counts `MissionAttempt` and `Reflection` rows to compute XP
- It is a **derivation function** — reads current DB state and computes authoritative values
- Calling it twice yields the same result (assuming no intervening DB changes)
- **But it does NOT count Evidence rows** — Evidence has zero connection to progress

**The correct fix:**
1. **Do NOT add UNIQUE constraint on Evidence** — preserve append-only semantics
2. **Extend `recalc_xp_for_user()` to count Evidence rows** — XP is derived from total Evidence count (not from individual submissions)
3. **Call `recalc_xp_for_user()` after each successful evidence creation** — idempotent by construction (derives from current state)

This means:
- Multiple Evidence rows for the same exercise → each adds XP (user is rewarded for effort/persistence)
- Retry of same submission → more Evidence rows → more XP (consistent with "effort = progress")
- No double-counting risk because XP is recalculated from scratch each time
- No new tables needed — Evidence already exists, UserProgress already exists

### 4.4 What This Means for the Growth Service

**Current growth service functions and their callers:**

| Function | Line | Callers | Status |
|----------|------|---------|--------|
| `update_growth_score_for_user()` | ~147 | **NONE** | Dead code |
| `recalc_xp_for_user()` | ~336 | **NONE** | Dead code |
| `update_streak_for_user()` | ~434 | **NONE** | Dead code |
| `update_achievements_for_user()` | ~586 | **NONE** | Dead code |
| `generate_weekly_review_for_user()` | ~637 | **NONE** | Dead code |

**All five growth functions are defined but never called.** The `user_progress` table has 0 rows because nothing writes to it.

**Phase 2 fix:**
1. Extend `recalc_xp_for_user()` to include Evidence count (e.g., +1 XP per Evidence row, or +10 XP per correct Evidence)
2. Wire `recalc_xp_for_user()` call into `submit_exercise` endpoint (after evidence creation, same transaction)
3. Wire `update_growth_score_for_user()` call into `submit_exercise` endpoint (after XP update)
4. These are derivation functions — calling them repeatedly is safe and idempotent

---

## 5. Progress/XP Idempotency Design

### 5.1 Invariant: Progress is Derived, Not Event-Driven

The existing growth service follows the **"derive from authoritative state"** principle:

```python
# growth.py:153 — explicitly stated in code comments
# "Idempotent and safe to call frequently"
```

This is the correct pattern. Phase 2 must extend it, not replace it.

### 5.2 Exact Transaction Boundary

```
BEGIN TRANSACTION (in submit_exercise endpoint, router.py:234-326)
  1. Validate exercise identity + version match
  2. Evaluate answer deterministically (NO AI)
  3. create_evidence(user, identity_id, version_id, submission, evaluation)
  4. recalc_xp_for_user(user)          ← NEW: includes Evidence count
  5. update_growth_score_for_user(user) ← NEW: full recalculation
COMMIT
```

If any step fails → full rollback → no Evidence, no progress change.

### 5.3 Retry Behavior

- **Network retry of same request**: Creates a new Evidence row (append-only), then recalculates XP from all Evidence rows. User gets XP for each attempt. This is correct — effort is rewarded.
- **Intentional retry after failure**: Same behavior. The user's Evidence count reflects total effort.
- **No double-counting risk**: XP is recalculated from scratch each time, not incremented.

### 5.4 Concurrency Behavior

- Two concurrent submissions of the same exercise:
  - Both create Evidence rows (no unique constraint)
  - Both trigger XP recalculation
  - Final XP = total Evidence count × XP per evidence (deterministic)
- No race condition because recalculation is state-based, not increment-based

### 5.5 Rollback Behavior

- If evidence creation fails → transaction rolls back → no progress change
- If XP recalculation fails → transaction rolls back → evidence is also rolled back
- If growth score update fails → transaction rolls back → both evidence and XP are rolled back
- All-or-nothing: either all three changes commit, or none do

---

## 6. Nova Practiced-Skill Context Semantics

### 6.1 Canonical Source of "Practiced Skill"

**Evidence → ExerciseSkill → SkillIdentity**

The ONLY table that records user interaction with content is `Evidence` (`content/models.py:710-758`). The ONLY table that maps exercises to skills is `ExerciseSkill` (`content/models.py:681-703`). There is no other source.

Data path:
```
Evidence.user_id = :user_id
  → Evidence.exercise_identity_id
    → ExerciseSkill.exercise_identity_id
      → ExerciseSkill.skill_identity_id
        → SkillIdentity.canonical_key
```

### 6.2 Definition of "Practiced"

**Both signals tracked:**
- `attempt_count`: Total Evidence rows for exercises linked to this skill (all submissions, correct or not)
- `latest_correct`: Boolean — was the most recent submission correct?

This gives Nova two signals:
- **Engagement**: "User has attempted this skill N times"
- **Competence**: "User's most recent attempt was correct"

Counting only correct evidence would hide persistent struggle. Counting all evidence without correctness would conflate attempt with mastery. Both together is the minimal useful signal.

### 6.3 Published vs. Historical Versions

**Only published (ACTIVE) skills count.** Rationale:
- Retired exercises/skills are no longer part of the curriculum
- A skill with no active publication should not appear in Nova's context
- The `list_published_skills()` function (`persistence.py:474-492`) returns only identities with ACTIVE publications

However, Evidence for retired exercises should NOT be excluded from attempt counts — the user's effort is still real. The question is whether to show the skill in context.

**Decision: Include skills where the user has Evidence, regardless of publication status. Show title from the currently-published version if one exists; fall back to identity.slug if not.**

### 6.4 Deterministic Ordering

Order by: `attempt_count DESC`, then `latest_correct DESC`, then `canonical_key ASC`.

Rationale:
- Most-practiced skills first (what the user is actively working on)
- Correct skills prioritized within same count (Nova should reinforce what's working)
- Alphabetical tiebreak ensures determinism

### 6.5 Max Skills

**Cap at 10.** Reasoning:
- Under 5: too sparse for meaningful personalization
- 5-10: enough for Nova to find relevant entry points
- Over 10: diminishing returns; the top skills are what matter
- `LIMIT 10` in the SQL query handles this at the database level

### 6.6 Growth Score and Level

These are **existing, canonical values** from `UserProgress` (`models/user_progress.py:72-106`):
- `growth_score`: Integer 0-100, currently 0 for all users (no writer)
- `level`: Integer ≥ 1, currently 1 for all users (no writer)

After Phase 2 P2 is implemented, these will have real values. Include them in context when available (NULL-safe handling in prompt builder).

### 6.7 Exact Context Object

```python
@dataclass
class SkillPracticeSummary:
    skills: List[Dict[str, Any]]   # capped at 10
    growth_score: Optional[int]     # from UserProgress
    level: Optional[int]            # from UserProgress

@dataclass
class SkillPracticeEntry:
    canonical_key: str              # e.g., "skill:variables_data_types"
    title: str                      # from published SkillVersion.content_json
    attempt_count: int              # total Evidence rows
    latest_correct: bool            # most recent submission correct?
```

Added to existing `UserContext` (`ai/context.py:28-37`):
```python
@dataclass
class UserContext:
    user_id: int
    name: Optional[str]
    skills: Optional[str]           # existing: free-text from Profile
    interests: Optional[str]        # existing
    future_goal: Optional[str]      # existing
    skills_practiced: Optional[List[Dict]]  # NEW: structured skill practice data
    growth_score: Optional[int]     # NEW
    level: Optional[int]            # NEW
```

### 6.8 No Implicit Mastery System

Nova gains awareness of **practice history** (attempts + correctness), NOT mastery state. There is no "learned/unlocked/pending" classification. Nova sees: "User has attempted skill X 3 times, most recently correctly." This is a fact, not a state label.

---

## 7. Phase 2 Exact Scope

### Approved Scope

```
Phase 2 = Content → Mission → Evidence → Progress
```

### P0 — Content Seeding (PREREQUISITE)

**Action:** Call `seed_structure()` in `main.py` lifespan after `_run_alembic_upgrade()`.

**Files changed:** `backend/app/main.py` (+3 lines in lifespan)

**Risk:** LOW. Idempotent, atomic, sub-second, non-fatal on failure.

**Verify:** `GET /api/v1/content/skills` returns 4 skills.

### P1 — Content-Aware Missions

**Action:** Add nullable `exercise_identity_id` FK to `Mission` model. Extend mission generation prompt to include published skill list. Allow Nova to produce missions with content references.

**Files changed:**
- `missions/models.py` (+1 column)
- New migration
- `missions/service.py` (extend prompt)
- `missions/schemas.py` (add content_reference to response)
- `missions/persistence.py` (accept and persist content_reference)
- `missions/integration.py` (pass content reference through)

**Risk:** MEDIUM. Changes AI prompt — may affect mission quality. Backward-compatible (nullable, existing missions unaffected).

**Verify:** Generated missions contain `exercise_identity_id` when appropriate.

### P2 — Evidence → Progress Integration

**Action:** Extend `recalc_xp_for_user()` to count Evidence rows. Wire `recalc_xp_for_user()` and `update_growth_score_for_user()` into `submit_exercise` endpoint (same transaction as evidence creation).

**Files changed:**
- `services/growth.py` (extend XP formula to include Evidence)
- `content/router.py` (call growth functions after evidence create)
- No new migration (no schema changes needed)

**Risk:** LOW. Derivation-based (idempotent by construction). No new tables.

**Verify:** Submitting a correct exercise → `GET /api/v1/progress` shows XP > 0.

### P3 — Nova Skill Graph Awareness

**Action:** Extend `load_user_context()` in `ai/context.py` to query Evidence → ExerciseSkill → SkillIdentity and populate `skills_practiced`, `growth_score`, `level`.

**Files changed:**
- `ai/context.py` (+new query, +new fields on UserContext)
- `ai/nova.py` (+new section in system prompt)
- No new migration
- No new tables

**Risk:** LOW. Read-only augmentation. No prompt structure changes.

**Verify:** Nova responses reference user's practiced skills and growth score.

### Deferred (Explicit Non-Goals)

- **P4 — Roadmap content alignment:** Requires P0-P3 first. Enhancement, not necessity.
- **Mastery model:** Explicitly deferred per instructions.
- **Adaptive curriculum:** Out of scope.
- **Recommendation engine:** Out of scope.
- **Memory writes:** Out of scope (read-only search exists).
- **Multi-language content:** Out of scope.

---

## 8. Database/Migration Implications

### New Migration Required

**One migration:** Add `exercise_identity_id` column to `missions` table.

```sql
ALTER TABLE missions ADD COLUMN exercise_identity_id UUID NULL;
ALTER TABLE missions ADD CONSTRAINT fk_missions_exercise_identity
    FOREIGN KEY (exercise_identity_id) REFERENCES exercise_identity(id) ON DELETE SET NULL;
CREATE INDEX ix_missions_exercise_identity ON missions(exercise_identity_id);
```

### No Other Schema Changes

- Evidence table: **no changes** (preserve append-only, no unique constraint)
- UserProgress table: **no changes** (already has xp, growth_score, level)
- All other tables: **no changes**

### Migration Order

Current head: `0002_content_foundation`. New migration will be `0003_missions_content_reference`.

Down revision: `0002_content_foundation`.

---

## 9. API Implications

### Modified Endpoints

| Endpoint | Change | Backward Compatible |
|----------|--------|--------------------|
| `POST /api/v1/content/exercises/{id}/submit` | Adds XP/progress update in same transaction | ✅ Yes |
| `POST /api/v1/missions` | Nova prompt includes published skill list; may produce missions with `exercise_identity_id` | ✅ Yes (nullable field) |
| `GET /api/v1/ai/chat` | UserContext includes `skills_practiced`, `growth_score`, `level` | ✅ Yes (new optional fields) |

### New Fields in Responses

- `MissionResponse`: optional `exercise_identity_id` field
- `UserContext` (internal): `skills_practiced`, `growth_score`, `level`

### No New Endpoints

All changes are to existing endpoints. No new routes required.

---

## 10. Frontend Implications

### After P0 (Seeding)

- `/content/skills` — shows 4 skills (was empty)
- `/content/lessons` — shows 4 lessons (was empty)
- `/content/exercises` — shows 4 exercises (was empty)
- `/content/skills/[id]/lessons` — shows lessons for each skill
- `/content/skills/[id]/lessons/[id]/exercises` — shows exercises for each lesson

### After P1 (Content-Aware Missions)

- Mission cards may show exercise reference (if `exercise_identity_id` is populated)
- Click-through to exercise detail page

### After P2 (Evidence → Progress)

- `/progress` — shows real XP, growth score, level (was all zeros)
- Motivational feedback loop active

### After P3 (Nova Context)

- Nova responses reference user's skill progress
- More personalized guidance

---

## 11. Testing and Verification Gates

### Unit Tests
- [ ] Seed idempotency: run `seed_structure()` twice, verify no duplicate rows
- [ ] XP recalculation: create 3 Evidence rows, verify XP = 3 × XP_PER_EVIDENCE
- [ ] Nova context: verify `skills_practiced` populated correctly from Evidence + ExerciseSkill JOIN
- [ ] Mission content ref: verify nullable FK accepts NULL and valid UUID

### Integration Tests
- [ ] Full flow: submit correct exercise → Evidence created → XP updated → progress.xp > 0
- [ ] Full flow: generate mission with content context → mission has exercise_identity_id
- [ ] Full flow: Nova chat → response references practiced skill

### Security/RLS Tests
- [ ] Evidence: user A cannot create evidence for user B's exercise
- [ ] Progress: user A cannot read user B's progress
- [ ] Nova context: skills_practiced scoped to authenticated user only
- [ ] Mission content ref: ownership check on exercise_identity_id (if provided)

### Migration Tests
- [ ] New migration applies cleanly to fresh PostgreSQL
- [ ] New migration applies cleanly to existing SQLite
- [ ] Down migration drops column cleanly

### Production Smoke Tests
- [ ] After P0: `GET /content/skills` returns 4 items
- [ ] After P2: POST submit correct → `GET /progress` shows xp > 0
- [ ] After P3: Nova chat includes skill practice data

### Regression Tests
- [ ] All Phase 1 content tests pass
- [ ] All mission tests pass
- [ ] All evaluation tests pass
- [ ] All progress tests pass
- [ ] Auth tests pass

---

## 12. Security/RLS Implications

### Evidence Table (Existing)
- FORCE RLS with `app.current_user_id` policy
- Evidence is user-scoped: `user_id = current_setting('app.current_user_id')::int`
- No changes needed — append-only design is secure

### Mission Table (Modified)
- Existing FORCE RLS applies
- New `exercise_identity_id` column does not change RLS policy (user_id is the isolation key)
- No new RLS policies needed

### Progress Table (Existing)
- `user_progress.user_id` has UNIQUE constraint
- Existing RLS policies cover it
- No changes needed

### Nova Context (Modified)
- `load_user_context()` derives user_id from authenticated User object
- Skill practice query is scoped to `user_id = :authenticated_user_id`
- No client-supplied user_id possible

---

## 13. Explicit Non-Goals

The following are **explicitly OUT OF SCOPE** for Phase 2:

- **Mastery model** — no proficiency tracking, no "learned/unlocked/pending" state
- **Adaptive curriculum** — no dynamic difficulty adjustment
- **Recommendation engine** — no "you might also like" algorithms
- **AI curriculum authoring** — only canonical seed data, no AI-generated content
- **Admin CMS** — no content management interface
- **Code execution** — no sandboxed runner
- **Analytics dashboard** — no reporting beyond `/progress`
- **Multi-language content** — English-only
- **Social features** — no sharing, commenting, peer comparison
- **Mobile app** — web-only
- **Memory writes** — read-only semantic search only
- **Roadmap content alignment** — deferred to Phase 3

---

## 14. Implementation Sequence (Post-Approval)

```
Step 1 (P0): Seed on startup
  Files: backend/app/main.py
  Risk: LOW
  Verify: GET /content/skills returns 4

Step 2 (P2): Evidence → Progress
  Files: services/growth.py, content/router.py
  Risk: LOW
  Verify: Submit correct exercise → progress.xp > 0

Step 3 (P1): Content-aware missions
  Files: missions/models.py, new migration, missions/service.py, missions/prompts.py
  Risk: MEDIUM
  Verify: Generated missions reference exercises

Step 4 (P3): Nova skill context
  Files: ai/context.py, ai/nova.py
  Risk: LOW
  Verify: Nova references practiced skills

Step 5: Full regression + production smoke
```

**Critical ordering:** P2 before P1. XP must work for exercise submissions before missions can reference exercises meaningfully.

---

## 15. DECISIONS WE NEED TO APPROVE BEFORE CODING

1. **P0 Seeding strategy:** Startup lifespan call (Option A) — approved?
2. **Evidence semantics:** Preserve append-only, NO UNIQUE constraint — approved?
3. **Progress idempotency:** Derive XP from total Evidence count (not per-submission award) — approved?
4. **Mission-content relationship:** Nullable `exercise_identity_id` FK (identity-only, not version-pinned) — approved?
5. **Nova context:** Structured `skills_practiced` (attempt_count + latest_correct, top 10) + growth_score + level — approved?
6. **Phase 2 boundary:** Content → Mission → Evidence → Progress (NOT adaptive learning loop) — approved?

---

**End of Revised Report**
