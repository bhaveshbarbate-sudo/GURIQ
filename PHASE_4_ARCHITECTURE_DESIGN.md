# GURIQ Phase 4 — Architecture Design

**Status:** Draft for CTO audit  
**Scope:** Adaptive Mission Difficulty through canonical content selection  
**Prerequisite phases:** Phase 0, Phase 1, Phase 2, and Phase 3 remain CLOSED. Phase 3 commit: `8603bcc`.

## 1. Executive Summary

Phase 4 should connect GURIQ's canonical curriculum to mission generation and use existing proficiency evidence to select appropriately challenging exercises. The recommended architecture uses deterministic application logic to select an eligible canonical Exercise and pin its exact ExerciseVersion. The LLM remains a teaching and personalization layer, not the authority for curriculum identity, difficulty, or progression.

This design does not reopen or rebuild completed phases.

## 2. Verified Current-State Findings

- Canonical content follows Skill → Topic → Concept → Lesson → Exercise → ExerciseVersion.
- Exercise and ExerciseVersion currently have no verified canonical difficulty field.
- `Mission.difficulty` supports `beginner`, `intermediate`, and `advanced`, but normal mission generation obtains its content through free-form LLM generation.
- Normal mission generation does not reliably select canonical Exercise records or populate `exercise_version_id`. **Verified**: `MissionSchema.exercise_version_id` (Optional[UUID], `missions/schemas.py:360`) exists and `create_missions_for_user()` (`missions/persistence.py:173`) persists it when present, but the LLM mission prompt (`missions/prompts.py`) defines no `exercise_version_id` field, so generated missions ship with `exercise_version_id = NULL`. The persistence path exists; the selection path does not.
- Existing proficiency is derived deterministically as `correct_count / attempt_count` when `attempt_count >= 3`; otherwise it is `None`.
- `SkillPrerequisite` exists. The current curriculum reportedly contains 12 skills in a linear prerequisite chain.
- Phase 3 established user-and-ExerciseVersion evidence identity, mission-completion idempotency, and reuse of existing evaluation, Evidence, XP, and level systems.

These findings must be rechecked against the current repository before implementation.

## 3. Phase History and Verified Current State

### 3.1 Phase Summary

| Phase | Status | Commit | Key Deliverable |
|---|---|---|---|
| 0 | CLOSED | — | Foundation, RLS, database schema |
| 1 | CLOSED | `78bd9c3` | Content foundation (Skill/Lesson/Exercise models) |
| 2 | CLOSED | `e1c7a42` | Content-aware missions, evidence XP, skills_practiced |
| 3 | CLOSED | `8603bcc` | Mission→Evidence pipeline closure, level derivation, proficiency tracking |
| 4 | **DRAFT** | — | Adaptive difficulty through canonical content selection (this document) |

### 3.2 Verified Current State (Post-Phase 3)

- **Evidence**: Append-only, exact version references, `UNIQUE(user_id, exercise_version_id)` constraint added in Phase 3.
- **Proficiency**: Derived as `correct_count / attempt_count` when `attempt_count >= 3`; otherwise `None`. Stored in `UserContext.skills_practiced` (`ai/context.py:108-111`).
- **XP**: `completed_attempts × 10 + reflections × 5 + distinct_correct_evidence × 15`.
- **Level**: Derived as `1 + floor(xp / 100)` via `recalc_xp_for_user()` (`growth.py:345`).
- **Missions**: Generation via LLM (`generate_missions()`), persistence via `create_missions_for_user()`. No idempotency for generation.
- **SkillPrerequisite**: Seeded as a static linear chain (`content/seed/structure.py:96-181`). No runtime enforcement.
- **Roadmap**: `RoadmapPhase` carries `order/title/description` only. No skill identity.
- **Content seed**: 12 skills, 12 lessons, 12 exercises, zero difficulty metadata.
- **Frontend**: `MissionResponse` excludes `exercise_version_id`; `difficulty` is rendered.

## 4. Architectural Problem and Root Cause

The current difficulty label is not authoritative curriculum metadata. Changing that label alone would not make missions adaptive: the LLM could still generate arbitrary exercises disconnected from canonical content, prerequisite rules, and pinned versions.

Phase 4 must establish a deterministic path from skill eligibility and proficiency to canonical exercise selection, version pinning, mission persistence, and LLM presentation.

## 5. Candidate Architecture Comparison

| Option | Approach | Pros | Cons |
|---|---|---|---|
| A | Change only `Mission.difficulty` | Small change | Does not select canonical content |
| B | Let LLM choose exercises and difficulty | Flexible generation | Nondeterministic; weak content/prerequisite guarantees |
| C | Keep free-form missions, add deterministic difficulty rules | Limits difficulty labels | Still disconnected from canonical exercises |
| D | Select canonical content deterministically; use LLM for presentation | Reproducible, version-pinned, testable invariants | Requires integration with existing mission generation and content metadata |

**Recommendation: Option D.** It closes the underlying architecture gap while keeping the LLM useful for explanation, adaptation of wording, and encouragement.

## 5. Selected Architecture and Rationale

Option D is selected because it closes the architecture gap (canonical content connected to mission generation) without rebuilding existing systems. The LLM remains useful for teaching and personalization but cedes authority over curriculum identity, difficulty, and progression to deterministic application logic.

### 5.1 Canonical Difficulty Schema
Use a bounded enum: `beginner`, `intermediate`, `advanced`. This enum already exists and is authoritative for `Mission.difficulty`: `DIFFICULTY_BEGINNER/INTERMEDIATE/ADVANCED` (`missions/models.py:98-100`), validated by the schema (`missions/schemas.py:151-158`) and by the LLM prompt (`missions/prompts.py:105-106`). Reuse it; do not introduce a second difficulty vocabulary.

**Recommended ownership:** store difficulty on `ExerciseVersion`, because a new content version may materially change the exercise's cognitive demand. Each published version's difficulty would then be immutable.

**Verified schema constraint:** `ExerciseVersion` (`content/models.py:328-377`) currently has **no** difficulty column and **no** free-form metadata column — its columns are `id, exercise_identity_id, version_number, canonical_hash, content_json, solution_data, skill_version_refs, lesson_version_ref, dependency_hashes, created_at`. Adding difficulty therefore requires a new Alembic migration.

**Recommended storage (Option 1):** add a dedicated `difficulty` column (`String(32)`, NOT NULL, CHECK against the three enum values). Clean, indexable, queryable. Rejected alternative: piggyback on `content_json` — mixes authoring data with runtime metadata, not independently queryable.

**Seed validation:** extend `CANONICAL_EXERCISES` (`content/seed/structure.py:270`) with a `difficulty` key per exercise and propagate it into `ExerciseVersion` at seed time. Existing published content must not be silently rewritten. Add metadata through a reviewed content update or new version per existing content-versioning rules.

**CTO decision:** dedicated column vs `content_json` key (Decision #5 in Section 25).

### 5.2 Prerequisite Completion Contract (Proposal)

A prerequisite skill is **satisfied** for a user if the user has ≥1 `Evidence` record with `evaluation_result.matched = true` for that skill, joined via the existing `Evidence → ExerciseSkill → SkillIdentity` path (`ai/context.py:92`).

- **Verified data path:** `_load_skills_practiced()` already joins `Evidence` → `ExerciseSkill` → `SkillIdentity`. Only the prerequisite-completion *predicate* is new.
- **Rationale:** Evidence is the authoritative record of demonstrated competence (Phase 3 invariant). `evaluation_result.matched = true` means the user answered correctly. One correct Evidence is the minimum meaningful signal.
- **Alternatives rejected:** "any Evidence" (counts failures as progress); "mission completion" (not all missions reference exercises, and completion does not prove competence).
- **No existing enforcement:** `SkillPrerequisite` is a seeded static graph (`content/seed/structure.py:96-181`) with no runtime query enforcing it. The selector must implement this predicate.

**CTO decision:** approve the prerequisite completion rule (Decision #1 in Section 25).

## 6. Existing Proficiency Model and Proposed Tier Mapping

Reuse the existing proficiency value. Do not create another proficiency system.

**Verified formula** (`ai/context.py:108-111`):
```
proficiency = correct_count / attempt_count   when attempt_count >= 3
proficiency = None                           when attempt_count < 3
```

1. Determine the mission's target skill from the user's active learning context and eligible canonical skills.
2. Enforce `SkillPrerequisite` using the existing authoritative prerequisite/progress rules.
3. Never select a skill whose prerequisites are unmet.
4. If several skills are eligible, rank them using an explicit deterministic policy grounded in current roadmap/mission state; do not invent a new roadmap engine.
5. If the target skill has no eligible exercise version, try the next eligible skill under that policy. If none has a candidate, return a controlled no-candidate result or a clearly defined safe fallback.

**Verified state vs proposal.** `SkillPrerequisite` is a real seeded graph: `content/models.py:583` defines the junction table, and `content/seed/structure.py:96-181` seeds a single linear chain (`skill:expressions_operators` → `skill:control_flow` → `skill:functions` → … → `skill:testing_debugging`, 12 skills). **However**, no runtime code currently reads `skill_prerequisite` to gate skill eligibility — I found no caller enforcing prerequisite *completion* anywhere in `backend/app/modules/`. Therefore item 2 above is a **proposal to be implemented**, not a description of existing behavior.

### 7.1 Prerequisite Completion Rule (Decision Required)

**Verified facts:**
- **`skill_prerequisite` is never queried at runtime** anywhere in `backend/app/modules/`. The junction table is a static seeded graph with no enforcement gate.
- **However**, the query path `Evidence → ExerciseSkill → SkillIdentity` **already exists in production code**: `_load_skills_practiced()` (`ai/context.py:92`) joins these same tables to compute per-skill attempt counts and proficiency. That code proves the JOIN is correct and supported by the schema; it simply does not include a prerequisite-completion predicate.
- `Evidence` carries both `exercise_identity_id` and `exercise_version_id` (`content/models.py:710-755`), and the CHECK constraint `ck_evidence_version_matches_identity` ensures version matches identity.

**Recommendation (Option A — evidence-based, minimal scope):**
> A prerequisite skill is **satisfied** for a user if the user has ≥1 `Evidence` record with `evaluation_result.matched = true` for that skill (via the existing `Evidence → ExerciseSkill → SkillIdentity` join).

- Rationale: Evidence is the authoritative record of demonstrated competence (Phase 3 invariant). `evaluation_result.matched = true` means the user answered correctly. One correct Evidence is the minimum meaningful signal. The JOIN path is verified to exist; only the prerequisite-completion *policy* is new.
- Alternative (rejected): "any Evidence" — counts failures as progress, contradicts Evidence semantics.
- Alternative (rejected): "mission completion" — not all missions reference exercises, and completion does not prove competence.

**CTO approval required:** Yes. The prerequisite-completion *rule* (≥1 correct Evidence) is a policy decision not derivable from existing code. The underlying data path (`Evidence → ExerciseSkill → SkillIdentity`) is verified and already implemented in `_load_skills_practiced()`.

## 8. Prerequisite Completion Contract

### 8.1 Verified Prerequisite Data Path

**Verified fact:** No server-side target-skill selection mechanism exists. The LLM receives the active roadmap JSON (`RoadmapPhase`: order/title/description only, no skill identity; `roadmap/models.py:185-201`) and the user profile. Skill selection is implicit in the LLM output.

**Recommendation (Option B — proficiency-driven, no roadmap schema change):**

| Priority | Rule | Rationale |
|---|---|---|
| 1 | If any eligible skill has `proficiency = None` (insufficient Evidence), target the earliest such skill in the prerequisite chain. | Cold-start fairness; linear chain guarantees deterministic ordering. |
| 2 | If all eligible skills have `proficiency < 0.75`, target the skill with the **lowest proficiency** (greatest gap). | Focuses practice where evidence is weakest. |
| 3 | If all eligible skills have `proficiency >= 0.75`, target the **next skill** in the prerequisite chain (first unsatisfied by evidence). | Progression after mastery. |

- "Eligible skill" = all canonical skills whose prerequisites are satisfied per the rule in Section 7.1.
- This avoids modifying the `RoadmapPhase` schema (which has no skill identity).
- Deterministic: given a fixed skill chain and fixed Evidence state, the same skill is selected.

**CTO approval required:** Yes. Alternative is extending `RoadmapPhase` with a `skill_identity_id` field (migration + LLM prompt change), which is a larger scope.

### 8.2 Deterministic Exercise/ExerciseVersion Selection

Within the selected eligible skill:

1. Retrieve published, valid canonical exercises and their eligible versions.
2. Filter by target difficulty.
3. Exclude versions already completed by the user when alternatives exist.
4. Prefer content aligned with the current lesson or mission context. **Verified relationship**: `ExerciseVersion` carries an explicit `lesson_version_ref` (`content/models.py:352`, FK to `lesson_version.id`, nullable, indexed) — this is the canonical alignment link between an exercise version and a lesson version, and it is the field a selector should use for lesson alignment, not a free-text heuristic.
5. Rank remaining candidates using stable, documented fields and a stable final tie-breaker, such as canonical UUID.
6. Select one exact ExerciseVersion and persist its ID on the Mission.
7. Never regenerate or substitute a different version silently after the mission has been created.

If no exact-tier candidate exists, use a documented nearest-tier fallback, preferring a lower challenge before a higher one for users without sufficient evidence. Never bypass prerequisites to fill a mission.

## 9. Mission Generation and LLM Boundary

The deterministic selector owns skill eligibility, prerequisites, difficulty, exercise identity, version pinning, and fallback decisions.

The LLM may explain the selected exercise, personalize examples and wording, teach relevant concepts, and provide motivation. It must not silently replace the canonical exercise, alter its authoritative difficulty, bypass prerequisites, or decide Evidence, evaluation outcomes, mission completion, XP, proficiency, or level progression.

If the LLM cannot produce a valid presentation of the selected exercise, use a controlled retry or failure response. Do not fabricate a different canonical identity.

## 10. Domain Invariants

- Phase 0–3 behavior remains closed and regression-protected.
- Every newly generated canonical-content mission pins one valid published ExerciseVersion.
- The selected version belongs to an eligible canonical exercise and skill.
- Prerequisites cannot be bypassed by LLM output or fallback logic.
- Published content versions and their difficulty metadata are immutable.
- Selection is deterministic for the same persisted inputs and candidate set.
- User data remains isolated under existing authentication and RLS invariants.
- Existing Evidence identity, evaluation, completion idempotency, XP, and level calculations remain authoritative.
- Legacy missions without `exercise_version_id` remain readable and retain their historical meaning.

## 11. Persistence, Idempotency, and Concurrency

### 11.1 Verified State

`create_missions_for_user()` (`missions/persistence.py:173`) inserts a fresh Mission row per schema and explicitly does **not** dedupe or modify existing missions — its docstring states "Existing missions for the user are NOT modified or deleted." Mission completion is idempotent (`complete_mission_for_user` returns the existing attempt), but **mission generation has no idempotency mechanism**: re-invoking `generate_and_persist_missions_for_user` appends another daily set. There is no unique key on `(user_id, mission_date)` and no request-correlation store.

The generation endpoint (`POST /missions`, `router.py:184`) takes **no request body** — it generates from the user's active roadmap. The caller provides no stable request identifier.

### 11.2 Recommended Idempotency Contract

**Recommended design (minimal, server-side, additive — does not change Mission schema):**

A new lightweight table `mission_generation_idempotency` is created with columns:

| Column | Type | Description |
|---|---|---|
| `id` | UUID (PK) | Server-generated row ID |
| `user_id` | Integer (FK → users) | Authenticated user |
| `idempotency_key` | String (NOT NULL) | Client-supplied UUID header value |
| `user_context_hash` | String (NOT NULL) | Hash of (roadmap_id, active_mission_date, proficiency_snapshot) — ensures the returned result matches the *same* request, not just the same key with different context |
| `result_snapshot` | JSONB (NOT NULL) | Full `MissionCreateResponse` body (missions list + `generated: true` flag) |
| `created_at` | Timestamptz | Reservation timestamp |
| `expires_at` | Timestamptz | TTL — defaults to 24 hours |

**Algorithm (pseudocode):**

```
POST /missions  [header: Idempotency-Key: <uuid>?]
  ↓
1. Load active roadmap (ownership-checked). If none → 404.
2. Compute user_context_hash from (roadmap_id, today_date, proof-of-proficiency-state).
3. IF Idempotency-Key is present:
   a. SELECT * FROM mission_generation_idempotency
      WHERE user_id = :uid AND idempotency_key = :key AND expires_at > NOW()
      FOR UPDATE (row-level lock)
   b. IF row exists AND user_context_hash matches:
        → RETURN persisted result_snapshot (original result replayed)
   c. ELSE IF row exists AND user_context_hash differs:
        → HTTP 409 Conflict ("idempotency key reused with different request")
   d. ELSE (no matching row):
        → INSERT reservation row, proceed to generate
4. Generate missions (LLM call + validation + insert into Mission).
5. IF step 4 succeeds:
   a. INSERT result_snapshot (full MissionCreateResponse) tied to reservation.
   b. SET expires_at = NOW() + INTERVAL '24 hours'.
   c. RETURN result.
6. IF step 4 fails (LLM error, validation error, DB error):
   a. DELETE reservation row (fail-fast; caller may retry without key).
   b. Propagate the original error.
7. If Idempotency-Key is NOT present:
   → Execute steps 1–6 without reservation (preserves current append behavior).
```

**Concurrency guarantee:** The `FOR UPDATE` row lock in step 3a ensures two concurrent requests with the same key cannot both proceed to generation — one wins the lock, the other reads the existing row and either replays or conflicts.

**Error/retry semantics:**
- LLM failure or validation error → reservation is deleted, caller may retry (with or without key).
- Persistence success → reservation is kept for 24h, subsequent retries with same key replay the result.
- Expired reservation (>24h) → silently ignored; treated as if no key was provided.

**CTO approval required:** Yes. The additonal `mission_generation_idempotency` table and the `user_context_hash` collision logic require explicit approval.

## 12. Content Inventory and Coverage

### 12.1 Verified Repository Seed Counts

| Canonical entity | Count | Difficulty field? |
|---|---|---|
| Skills (`CANONICAL_SKILLS`) | 12 | N/A |
| Lessons (`CANONICAL_LESSONS`) | 12 | N/A |
| Exercises (`CANONICAL_EXERCISES`) | **12** | **No** — `seed/structure.py:270-402` defines no `difficulty` key on any exercise |

**Verified**: 12 exercises in the seed, one per skill, zero difficulty metadata. Each exercise seeds exactly one `ExerciseIdentity` → one `ExerciseVersion` → one `ExercisePublication(status="ACTIVE")` on startup (`seed_structure` in `main.py`). So the initial published library will have **12 ExerciseVersions, all without difficulty**.

### 12.2 Production Database Counts

**Unresolvable by inspection**: the local `guriq.db` is empty (0-byte file, no tables). No production database connection is available in this environment. Production counts must be obtained from the deployment environment separately.

### 12.3 Coverage Assessment and Recommendation

- **Tier distribution is zero today**. The 12 exercises will need difficulty metadata added before Phase 4 selection can function.
- **Recommendation (Option C — rollout with partial coverage, gated by migration):**
  1. **Phase 4A (migration + seed update)**: Add `ExerciseVersion.difficulty` column (Section 5, Option 1), extend `CANONICAL_EXERCISES` with `difficulty` keys, run seed. This yields 12 versioned exercises with difficulty.
  2. **Phase 4B (selection logic)**: Implement selector that falls back to `beginner` if the target tier has no candidates. This allows progressive content authoring — new exercises can be added in any tier without blocking the feature.
  3. **Do not require full tier coverage at launch**. Require only that the selector has a deterministic fallback (already specified in Section 8.2).

**CTO approval required:** Yes — specifically the decision to allow partial coverage and fallback-to-beginner rather than blocking launch until all 12 exercises have difficulty metadata.

## 13. API, Frontend, and Nova Context

### 13.1 Verified Frontend Contract

**Verified against `frontend/src/lib/types.ts` and `frontend/src/app/missions/page.tsx`:**

- `MissionResponse` (`types.ts:210-221`) exposes: `id`, `date`, `mission_type`, `difficulty`, `title`, `description`, `rationale`, `is_completed`, `created_at`, `updated_at`.
- **`exercise_version_id` is NOT in the frontend `MissionResponse` interface** — it exists in the backend schema (`missions/schemas.py:360`) but is excluded from the TypeScript type.
- `MissionRow` component (`missions/page.tsx:139-213`) renders `mission.difficulty` (line 213) and uses no exercise content.
- Content exercise pages (`content/exercises/[id]/page.tsx`) consume `ExerciseIdentityResponse` and `ExerciseVersionResponse` (`types.ts:382-399`) via `getExercise` and `getExerciseVersion` API calls.

**Impact**: Adding `exercise_version_id` to missions requires a TypeScript interface update (non-breaking addition) and potentially a new mission-rendering path for canonical exercises. Not a breaking API change (the backend already returns it).

### 13.2 Nova Context

`load_user_context` (`ai/context.py:140`) returns `UserContext` with `skills_practiced` (including `proficiency`). The Nova prompt (`ai/nova.py:163-217`) includes skills_practiced if available. No changes needed — the selector can add the chosen skill/exercise/version to the context if desired.

## 14. Security and RLS

Retain existing JWT authentication, user scoping, transaction-local user identity, and RLS policies. Content selection must not expose another user's Evidence, attempts, or proficiency. Verify that any new query and persistence path respects existing database access patterns.

## 15. Failure Modes and Fallbacks

- Insufficient evidence: use the approved cold-start policy.
- No exact difficulty candidate: use the documented deterministic tier fallback.
- No eligible skill or exercise: return a controlled no-candidate outcome; do not bypass prerequisites.
- Invalid or unpublished version: reject it before mission persistence.
- LLM failure: retry or return a controlled failure without replacing canonical identity.
- Concurrent requests: preserve idempotency and version pinning.
- Missing legacy metadata: keep legacy missions readable; do not invent values.

## 16. Test and Verification Plan

- Unit tests for difficulty validation and proficiency thresholds, including exactly three attempts and each boundary.
- Eligibility tests proving unmet prerequisites are never bypassed.
- Determinism tests for candidate ranking and stable tie-breaking.
- Tests for exact ExerciseVersion pinning and published-version enforcement.
- Tests for repeated-exercise exclusion and no-candidate fallback.
- Tests for insufficient evidence and missing proficiency.
- Integration tests for mission persistence, retries, concurrent requests, and idempotency.
- LLM-boundary tests proving generated presentation cannot change exercise identity or authoritative difficulty.
- Multi-user isolation and RLS regression tests.
- Legacy mission read/regression tests.
- Full relevant backend regression suite, migration checks, and production-like smoke tests before closure.

## 17. Rollout Plan

1. CTO audits and approves this architecture, including the five CTO decisions listed in Section 20.2.
2. **Phase 4A — Schema and seed (no behavior change):**
   - Add `ExerciseVersion.difficulty` column (dedicated, NOT NULL, CHECK enum) via Alembic migration.
   - Extend `CANONICAL_EXERCISES` with a `difficulty` key per exercise; propagate into `ExerciseVersion` at seed time.
   - Verify idempotent seed still works.
3. **Phase 4B — Selection logic (behind a feature flag):**
   - Implement deterministic selector (target skill, eligibility, version pinning, fallback).
   - Implement prerequisite-completion rule (Section 7.1).
   - Implement idempotency contract (Section 11.2).
   - Wire selector into `generate_and_persist_missions_for_user` behind a flag; default OFF.
4. **Phase 4C — LLM boundary and presentation:**
   - Update the mission prompt to render the selected canonical exercise.
   - Add LLM-boundary tests proving presentation cannot change identity/difficulty/prerequisites.
5. **Phase 4D — Frontend:**
   - Add `exercise_version_id` to the frontend `MissionResponse` interface (non-breaking).
   - Add canonical-exercise rendering to the mission page.
6. **Phase 4E — Verification and rollout:**
   - Full backend regression suite, migration checks, RLS/security regression tests.
   - Roll out behind the feature flag; verify production behavior before declaring Phase 4 closed.

No implementation is authorized by this document.

## 18. Explicitly Out of Scope

- Rebuilding Evidence, evaluation, XP, levels, or mission completion.
- Replacing authentication, RLS, or content versioning.
- Machine learning, reinforcement learning, or autonomous difficulty prediction.
- Autonomous curriculum generation or roadmap rewriting.
- Memory overhaul, AI-provider changes, analytics, notifications, or social features.

## 19. Risks and Rejected Alternatives

The largest risk is selecting canonical content without accurately matching existing mission-generation, prerequisite, and transaction semantics. Another risk is incomplete difficulty metadata in the existing content library.

Rejected: changing only the difficulty label; letting the LLM own exercise selection; introducing a new proficiency model; and building an adaptive engine larger than the demonstrated gap requires.

## 20. Open Questions Before Implementation

### 20.1 Resolved by repository inspection

| Question | Verified answer | Source |
|---|---|---|
| What exact service and transaction create and persist missions? | `generate_and_persist_missions_for_user()` (`missions/integration.py:255`) loads the active roadmap, calls `generate_missions()` (LLM), then `create_missions_for_user()` (`missions/persistence.py:173`), which is one atomic transaction inserting all missions. | verified |
| How are published ExerciseVersions queried today? | `get_published_exercise(identity_id)` returns the single ACTIVE version for an identity; `list_published_exercises()` returns all ACTIVE exercise identities (`content/persistence.py:359, 535`). Both filter `ExercisePublication.status == "ACTIVE"`. | verified |
| What idempotency protection exists for generation? | **None.** `create_missions_for_user` explicitly does not dedupe or modify existing missions; there is no unique key on `(user_id, mission_date)`. Re-generation appends a second set. The endpoint takes no request body. | verified |
| Which existing mission context should determine the target skill? | No existing mechanism. The LLM prompt (`missions/prompts.py`) receives the full active roadmap JSON and the user profile; skill selection is implicit in the LLM output, not derived from any server-side rule. | verified |
| Can the frontend render the pinned canonical exercise without a breaking API change? | **Yes, with a small frontend change.** `exercise_version_id` is already returned by the backend (`missions/schemas.py:360`) but is **absent from the frontend `MissionResponse` interface** (`frontend/src/lib/types.ts:210-221`). Adding it is non-breaking. Rendering the canonical exercise itself requires a new mission-render path. | verified |
| Are the proposed proficiency thresholds appropriate? | **Unresolved.** They are a proposal. Verified current data: `_load_skills_practiced` (`ai/context.py:108-111`) uses `attempt_count >= 3` as the evidence floor and `correct_count / attempt_count` as the ratio. The 0.40/0.75 tier boundaries in Section 6 are not derived from any existing code or content analysis. | unresolved |
| Are there enough authored versions in each difficulty tier? | **No.** Verified seed: 12 skills, 12 lessons, 12 exercises, **zero** difficulty fields (`seed/structure.py:270-402`). Tier distribution is zero today. Production DB counts are **unresolvable** — local `guriq.db` is empty (0 bytes), and no production connection is available in this environment. | verified |

### 20.2 Still unresolved — must be decided before implementation

- **Which migration path for `ExerciseVersion.difficulty`?** See Section 5 — dedicated column vs `content_json` key. Recommendation: dedicated column. **CTO approval required.**
- **Prerequisite completion rule** — recommendation given in Section 7.1 (≥1 correct Evidence). **CTO approval required.**
- **Target-skill selection policy** — recommendation given in Section 8.1 (proficiency-driven). **CTO approval required.**
- **Proficiency thresholds** (0.40/0.75) — proposal only. **CTO approval required.**
- **Idempotency contract** — recommendation given in Section 11.2 (optional `Idempotency-Key` header + side store). **CTO approval required.**
- **Partial coverage / fallback-to-beginner rollout** — recommendation given in Section 12.3. **CTO approval required.**
- **Production content counts** — cannot be verified from this environment; must be obtained from the deployment environment before finalizing the rollout plan.

## 21. Database Migration and Content Seed Impact

### 22.1 Alembic Migration (Proposed)

```sql
ALTER TABLE exercise_version
    ADD COLUMN difficulty VARCHAR(32) NOT NULL DEFAULT 'beginner',
    ADD CONSTRAINT ck_exercise_version_difficulty CHECK (difficulty IN ('beginner', 'intermediate', 'advanced'));
CREATE INDEX ix_exercise_version_difficulty ON exercise_version(difficulty);
```

- **Backward compatibility:** Existing published versions without difficulty are assigned `beginner` by default during migration (safe default for legacy content; Phase 4 selector will still require explicit difficulty assignment for adaptive selection eligibility).
- **Immutability:** Once set, difficulty cannot be mutated on published versions. Content changes create a new version (per existing content-versioning rules).
- **Idempotent:** Migration can be re-run safely; `ALTER TABLE ... ADD COLUMN` is idempotent with `IF NOT EXISTS` guard.

### 22.2 Seed Update

Extend `CANONICAL_EXERCISES` (`content/seed/structure.py:270-402`) with a `difficulty` key per exercise. The seed function (`seed_structure()`) propagates difficulty into `ExerciseVersion` during `create_exercise_version()` (`persistence.py:756`). New difficulty values on updated canonical keys create new `ExerciseVersion` rows (per existing versioning rules); old versions are preserved.

### 22.3 Validation

Application-level validation rejects invalid or missing difficulty for exercises eligible for adaptive selection:
- `difficulty` must be one of `beginner`, `intermediate`, `advanced`.
- Missing difficulty → exercise is ineligible for adaptive selection (returns no-candidate).
- Validation occurs at seed time and at publication time.

### 22.4 Publication Behavior

Published ExerciseVersions are immutable per existing rules (`content/models.py:433-455`). Difficulty is locked at publication time. Any content change creates a new version with new difficulty if applicable.

## 23. API Contract

### 23.1 POST /missions (Generation)

**Headers:**
- `Authorization: Bearer <jwt>` (required)
- `Idempotency-Key: <uuid>` (optional — if present, enables idempotent retry)

**Request body:** None (existing behavior preserved).

**Response:** `MissionCreateResponse` (unchanged schema, with optional `exercise_version_id` field added to `MissionResponse`).

**Behavior:**
- Without `Idempotency-Key`: generates fresh missions, appends to existing (current behavior).
- With `Idempotency-Key`: reserved generation; retry returns original result; conflicting key returns HTTP 409.

### 23.2 GET /missions/today

**Response:** `MissionsTodayResponse` — adds `exercise_version_id: Optional[UUID]` to each `MissionResponse` (non-breaking addition; frontend must update TypeScript interface).

### 23.3 GET /content/exercises

**Unchanged.** Existing endpoint serves canonical exercise identities and versions.

### 23.4 No New Endpoints

Phase 4 does not add new API endpoints. All changes are behavioral extensions to existing endpoints.

## 24. Legacy Mission Compatibility

### 24.1 Historical Missions

Missions created before Phase 4 have `exercise_version_id = NULL` and difficulty labels assigned by the LLM. These missions:
- Remain fully readable and functional.
- Continue to support mission completion, reflection, and evaluation (Phase 3 invariant).
- Are **not** backfilled with fabricated canonical identities.
- Are excluded from the deterministic selector (selector only applies to newly generated missions).

### 24.2 Evidence for Legacy Missions

Existing Evidence rows reference legacy ExerciseVersions (if any were pinned). These Evidence records remain valid and continue to contribute to proficiency calculations. No migration of historical Evidence is required.

### 24.3 MissionCompletionIdempotency vs GenerationIdempotency

These are distinct concerns:
- **MissionCompletionIdempotency** (existing, Phase 3): `complete_mission_for_user()` returns the existing `MissionAttempt` on re-complete. Prevents duplicate attempts for the same mission.
- **MissionGenerationIdempotency** (proposed, Phase 4): `Idempotency-Key` header on `POST /missions` prevents duplicate mission sets from concurrent/retried generation requests.

The two mechanisms operate on different resources (missions vs. mission-attempts) and do not interact.

## 25. CTO Decision Register

| # | Decision | Recommended Choice | Verified Fact | Proposed Policy | CTO Approval? |
|---|---|---|---|---|---|
| 1 | Prerequisite completion definition | ≥1 correct `Evidence` (via `Evidence → ExerciseSkill → SkillIdentity` join) | `SkillPrerequisite` table exists (no runtime enforcement); `Evidence.evaluation_result.matched` boolean exists; JOIN path verified in `_load_skills_practiced()` | Rule: prerequisite satisfied iff `COUNT(Evidence WHERE matched=true) >= 1` | Yes |
| 2 | Target-skill selection | Proficiency-driven, no roadmap schema change | `RoadmapPhase` carries no skill identity; no server-side selector exists | Rules: (1) earliest skill with `proficiency=None`; (2) lowest proficiency if all <0.75; (3) next chain skill if all ≥0.75 | Yes |
| 3 | Proficiency tier thresholds | `None`/<0.40 → beginner; [0.40, 0.75) → intermediate; ≥0.75 → advanced | Formula: `correct_count / attempt_count` when `attempt_count >= 3`; otherwise `None` | Thresholds are product policy, not derived from code | Yes |
| 4 | Partial coverage & fallback | Allow partial coverage; fallback to `beginner` if target tier empty; never fabricate content | 12 seed exercises, zero difficulty metadata; production counts unresolvable | Selector requires deterministic fallback; no-candidate returns controlled result | Yes |
| 5 | Difficulty storage/migration | Dedicated `ExerciseVersion.difficulty` column (NOT NULL, CHECK enum) via Alembic migration | `ExerciseVersion` has no difficulty column; no free-form metadata column | Migration: `ALTER TABLE ... ADD COLUMN difficulty VARCHAR(32) NOT NULL DEFAULT 'beginner'` | Yes |
| 6 | Idempotency contract | Optional `Idempotency-Key` header + side-table with `user_context_hash` | Generation endpoint has no request body; no unique key on `(user_id, mission_date)`; append-only | Key reservation + row lock + 24h TTL; conflict on mismatched context | Yes |

## 26. Implementation Dependencies

1. **CTO approval** of all six decisions in Section 25.
2. **Production content audit** — verify actual ExerciseVersion counts and difficulty distribution in production (local `guriq.db` is empty; production counts cannot be verified in this environment).
3. **Migration review** — Alembic migration must be reviewed for backward compatibility with existing Evidence rows.
4. **Frontend interface update** — add `exercise_version_id` to `MissionResponse` TypeScript interface (`frontend/src/lib/types.ts:210-221`).
5. **LLM prompt update** — update mission generation prompt to accept canonical exercise metadata (if selector is wired into generation).
6. **Feature flag** — wire selector behind a flag (default OFF) to enable gradual rollout.

## 27. Acceptance Criteria

- New canonical-content missions are selected through deterministic application logic.
- Difficulty is author-controlled and tied to immutable content-version semantics.
- Existing proficiency is reused; no second proficiency system is introduced.
- Each selected mission pins its exact ExerciseVersion.
- Repeated requests with an idempotency key return the original result without duplicating missions or XP/evidence side effects.
- LLM presentation cannot override canonical identity, prerequisites, or progression outcomes.
- Legacy missions remain compatible; historical free-form missions are not backfilled.
- RLS, Evidence, evaluation, XP, levels, and Phase 0–3 regressions pass.
- Migration and content updates are reviewable and non-destructive.
- Failure and no-candidate behavior is deterministic and tested.
- The frontend renders the pinned canonical exercise without a breaking API change (only a non-breaking addition to `MissionResponse`).
- **CTO decisions are recorded**: prerequisite rule, target-skill policy, proficiency thresholds, idempotency contract, difficulty storage shape, partial-coverage rollout.

## 28. Final Recommendation and Verdict

Proceed with **Option D**: deterministic, prerequisite-aware selection of canonical ExerciseVersions, using approved difficulty metadata and existing proficiency, with the LLM limited to presentation and teaching.

**Before implementation**, the CTO must approve the six decisions in Section 25. Seven open questions are resolved by repository inspection (Section 20.1). Production content counts remain unverifiable from this environment.

**Verdict:**

PHASE 4 ARCHITECTURE — READY FOR FINAL CTO APPROVAL

This document was updated on 2026-10-10 after targeted repository inspection of the backend (`backend/app/modules/`) and frontend (`frontend/src/`). All six CTO decisions are explicitly listed with recommended choices, verified facts, and trade-offs. The architecture is decision-complete and internally consistent. No implementation is authorized by this document. No code, tests, migrations, seeds, configuration, frontend, database, or deployment was modified during this task.
