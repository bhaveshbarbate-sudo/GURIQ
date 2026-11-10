# GURIQ PHASE 2 — FINAL ARCHITECTURE DECISION RECORD

**Date:** 2026-10-07
**Branch:** master | **HEAD:** 78bd9c3 "feat: complete phase 1 content foundation"
**Status:** Architecture gate complete — zero code edits, zero migrations, zero seed execution

---

## EXECUTIVE SUMMARY

**IMPLEMENTATION STATUS: READY**

Phase 2 is architecturally complete and ready for implementation. All five core decisions have been resolved against the actual codebase. The Phase 2 boundary is confirmed:

```
Phase 2 = Content → Mission → Evidence → Progress
```

Explicitly deferred: mastery, adaptive curriculum, recommendation engine, AI curriculum authoring, admin CMS, code execution, analytics dashboard, roadmap/content alignment.

---

## DECISION 1: STARTUP LIFESPAN SEEDING — APPROVED

**Resolution:** `seed_structure()` called in `main.py` lifespan after `_run_alembic_upgrade()`.

### Proof of Safety (all claims verified from code)

| Claim | Evidence |
|-------|----------|
| Determinism | `canonical_hash()` uses `json.dumps(sort_keys=True)` + SHA256 (structure.py:52-63); UUIDv5 from DNS namespace (models.py:86-91) |
| Idempotency | Hash-equality `continue` at structure.py:310, 429, 544 skips ALL writes on re-run |
| Concurrency | `pg_advisory_xact_lock` per-identity + DB partial unique index on ACTIVE publications |
| Failure | Single transaction, full rollback on any exception (structure.py:590-629) |
| No injection | Canonical data is hardcoded Python literals in structure.py:96-206 |
| Latency | ~120-180 queries empty DB (<500ms); ~36-48 queries warm (<50ms) |

**Why startup over explicit deploy command:** Matches existing alembic-on-startup pattern, eliminates human error, local dev ergonomics (no manual command).

---

## DECISION 2: EVIDENCE APPEND-ONLY SEMANTICS — CONFIRMED

**Resolution:** Evidence remains append-only. **NO UNIQUE constraint** on Evidence.

### Evidence is explicitly append-only (models.py:710-713)

```python
class Evidence(Base):
    """Append-only evidence record for a user's exercise submission.
    Exact version references ensure historical correctness."""
```

- **No UNIQUE constraints** — only non-unique indexes and version-matches-identity check constraint (models.py:746-755)
- Same exercise version submitted twice → two Evidence rows (persistence.py:378-437 has no dedup)
- Evidence stores BOTH `exercise_identity_id` + `exercise_version_id` for historical correctness (models.py:725-735)

### Idempotency boundary is at the PROGRESS layer, not Evidence layer

Progress is derived from authoritative DB state, not incremented on events:
- `recalc_xp_for_user()` counts rows → authoritative, idempotent by construction
- Calling twice produces same result (growth.py:153: "Idempotent and safe to call frequently")
- Evidence remains pure audit trail; no dedup needed

---

## DECISION 3: XP/PROGRESS SEMANTICS — RESOLVED

**Resolution:** Only **qualifying successful (correct) submissions** produce XP.

### XP Formula (Extended)

```python
XP_PER_MISSION = 10                    # existing
XP_PER_REFLECTION = 5                  # existing
XP_PER_EVIDENCE_CORRECT = 15           # NEW

evidence_xp = COUNT(DISTINCT exercise_identity_id 
                    WHERE evaluation_result::jsonb->>'correct' = 'true') × 15

total_xp = mission_xp + reflection_xp + evidence_xp
```

### Semantics

| Submission | XP Awarded | Reason |
|------------|------------|--------|
| 10× same exercise (all correct) | 15 XP total | Only first correct per exercise counts (bounded) |
| 10 different exercises (all correct) | 150 XP total | Each unique exercise contributes 15 XP |
| Incorrect then correct | 15 XP total | Only the correct one awards XP |
| 100 submissions/minute | Bounded | Derivation from DB state is naturally bounded (max 15 XP per exercise) |

### Why this aligns with GURIQ philosophy

From `docs/Phase_Roadmap.md`: *"Better Understanding → Better Nova → Better Personalization → Better Growth Results"*

XP must measure **genuine skill demonstration** (correct completion), not submission volume. Derivation-based idempotency ensures:
- XP is always authoritative (derived from state, not events)
- Never gamable (bounded by unique exercise count)
- Retries encouraged (no penalty for trying again)
- Consistent with existing server-authoritative pattern (growth.py:1-11)

### Growth Score

**No change to growth score formula** (5 components, weights sum to 100). Evidence XP feeds the XP meter only. The growth score remains:
- Mission completion rate (14d) × 30
- Reflection quality × 20
- Streak bonus × 20
- Skill progress × 15
- Activity diversity × 15

### Transaction Boundary

**Best-effort (non-fatal)** — Evidence commits first, then XP recalculates:
```
BEGIN (submit_exercise)
  validate → evaluate → create_evidence (commits)
  recalc_xp_for_user()          ← NEW
  update_growth_score_for_user() ← NEW (optional, growth score unchanged initially)
COMMIT
```
If recalc fails → evidence persists, XP corrects on next cycle. Consistent with Phase 2.9c evaluation integration pattern (fire-and-forget with failure isolation).

---

## DECISION 4: MISSION → CONTENT RELATIONSHIP — RESOLVED

**Resolution:** `Mission.exercise_version_id` FK to `exercise_version.id` (nullable, SET NULL).

### Why version (not identity)

**Identity-only FK was REJECTED** — it resolves to the current publication, which changes when a new version is published. A mission generated referencing v3 would silently point to v4 after republishing, destroying historical reproducibility.

**Evidence already uses the correct dual-FK pattern** (models.py:725-735):
- `exercise_identity_id` — stable pointer
- `exercise_version_id` — exact snapshot for historical correctness
- Check constraint ensures version matches identity (line 748-751)

**Missions need the same invariant:** A mission generated today must always reference the exact exercise version it was based on, even if that version is later retired.

### Exact Column Definition

```python
# missions/models.py
exercise_version_id = Column(
    PG_UUID(as_uuid=True),
    ForeignKey("exercise_version.id", ondelete="SET NULL"),
    nullable=True,
    index=True,
)
```

| Decision | Choice | Rationale |
|----------|--------|-----------|
| FK target | `exercise_version.id` | Immutable snapshot — never changes, never resolves to different content |
| Nullable | Yes | `reflect`/`progress_update` missions have no exercise |
| `ondelete` | `SET NULL` | Mission survives if version deleted (data correction edge case) |
| Index | Yes | Queries filter by this column |

### Migration DDL

```sql
ALTER TABLE missions
    ADD COLUMN exercise_version_id UUID NULL
    REFERENCES exercise_version(id) ON DELETE SET NULL;

CREATE INDEX ix_missions_exercise_version_id
    ON missions(exercise_version_id);
```

### API Schema

```python
# missions/schemas.py - MissionResponse
exercise_version_id: Optional[UUID] = Field(
    None,
    description="The exact exercise version this mission references. Null for non-exercise missions.",
)
```
`MissionCreateResponse` and `MissionsTodayResponse` inherit via `List[MissionResponse]`.

### Generation-Time Constraint

"Newly generated missions may only select published content" — enforced at **generation time** (service layer), not storage time.

```python
# missions/service.py — after Nova generates mission text:
active_version_id = get_active_publication_version_id(
    session, identity_id, ExercisePublication, 'exercise_version_id'
)
mission.exercise_version_id = active_version_id
```

### Frontend Behavior When Version Retired

- Version row still exists (immutable — models.py:328-377)
- FK resolves correctly
- Frontend renders the exact version with "retired" badge
- Submission validates against that specific version (not current publication)

---

## DECISION 5: NOVA PRACTICED-SKILL CONTEXT — RESOLVED

**Resolution:** Structured `skills_practiced` context from Evidence → ExerciseSkill → SkillIdentity.

### Canonical Source

`Evidence` → `ExerciseSkill` (junction) → `SkillIdentity`

```sql
SELECT 
    si.canonical_key,
    COUNT(e.id) AS attempt_count,
    (array_agg(e.evaluation_result->>'correct' ORDER BY e.created_at DESC))[1] = 'true' AS latest_correct
FROM evidence e
JOIN exercise_skill es ON e.exercise_identity_id = es.exercise_identity_id
JOIN skill_identity si ON es.skill_identity_id = si.id
WHERE e.user_id = :user_id
GROUP BY si.canonical_key
ORDER BY attempt_count DESC, latest_correct DESC
LIMIT 10;
```

### Context Object

```python
@dataclass
class SkillPracticeEntry:
    canonical_key: str
    title: str                      # from published SkillVersion.content_json['title']
    attempt_count: int              # total Evidence rows
    latest_correct: bool            # most recent submission correct?

@dataclass
class UserContext:
    user_id: int
    name: Optional[str]
    skills: Optional[str]           # existing: free-text from Profile
    interests: Optional[str]
    future_goal: Optional[str]
    skills_practiced: Optional[List[SkillPracticeEntry]]  # NEW
    growth_score: Optional[int]     # NEW
    level: Optional[int]            # NEW
```

### Semantics

| Signal | Meaning |
|--------|---------|
| `attempt_count` | Engagement / persistence |
| `latest_correct` | Current competence (most recent submission correct?) |
| `growth_score` + `level` | Overall progress (from UserProgress) |

### No Mastery System

Nova sees facts ("User attempted skill X 3 times, most recently correctly"), NOT state labels ("learned", "unlocked", "pending"). Mastery remains deferred.

---

## DECISION 6: PHASE 2 BOUNDARY — CONFIRMED

```
Phase 2 = Content → Mission → Evidence → Progress
```

### Explicitly Deferred (Non-Goals)

| Category | Deferred Items |
|----------|----------------|
| Mastery | Proficiency tracking, skill levels, "learned/unlocked" states |
| Adaptive curriculum | Dynamic difficulty adjustment, personalized paths |
| Recommendation engine | "You might also like" algorithms |
| AI curriculum authoring | Only canonical seed data |
| Admin CMS | No content management UI |
| Code execution | No sandboxed runner |
| Analytics dashboard | Beyond `/progress` |
| Multi-language | English only |
| Social features | No sharing, commenting, peer comparison |
| Mobile app | Web only |
| Memory writes | Read-only semantic search only |
| Roadmap/content alignment | Deferred to Phase 3 |

---

## DATABASE / MIGRATION IMPLICATIONS

### One New Migration: `0003_missions_exercise_version`

```sql
ALTER TABLE missions
    ADD COLUMN exercise_version_id UUID NULL
    REFERENCES exercise_version(id) ON DELETE SET NULL;

CREATE INDEX ix_missions_exercise_version_id
    ON missions(exercise_version_id);
```

### Schema Changes Summary

| Table | Change |
|-------|--------|
| `missions` | + `exercise_version_id` UUID NULL FK + index |
| All others | **No changes** (Evidence append-only preserved, no UNIQUE constraint, UserProgress unchanged) |

### Migration Order

Current head: `0002_content_foundation` → New: `0003_missions_exercise_version` (down_revision: `0002_content_foundation`)

---

## API / FRONTEND IMPLICATIONS

### Modified Endpoints

| Endpoint | Change |
|----------|--------|
| `POST /api/v1/content/exercises/{id}/submit` | Adds XP/progress update in same transaction |
| `POST /api/v1/missions` | Nova prompt includes published skills; missions may include `exercise_version_id` |
| `GET /api/v1/ai/chat` | UserContext includes `skills_practiced`, `growth_score`, `level` |

### Frontend

| After | What Works |
|-------|------------|
| P0 (Seeding) | `/content/skills`, `/content/lessons`, `/content/exercises` show 4 items each |
| P1 (Content Missions) | Mission cards show exercise reference (if `exercise_version_id`) |
| P2 (Evidence→Progress) | `/progress` shows real XP, growth score, level |
| P3 (Nova Context) | Nova references user's practiced skills |

---

## TESTING AND VERIFICATION GATES

### Unit Tests
- [ ] Seed idempotency: `seed_structure()` twice → zero duplicates
- [ ] XP derivation: 3 Evidence rows (correct) → XP = 45
- [ ] XP idempotency: call `recalc_xp_for_user()` twice → same result
- [ ] Nova context: `skills_practiced` populated from Evidence JOIN
- [ ] Mission FK: nullable FK accepts NULL and valid UUID

### Integration Tests
- [ ] Full flow: submit correct exercise → Evidence created → XP = 15
- [ ] Full flow: mission generated with content context → `exercise_version_id` populated
- [ ] Full flow: Nova chat → response references practiced skill
- [ ] Version retire: mission with retired exercise_version_id still renders

### Security/RLS Tests
- [ ] Evidence: user A cannot create evidence for user B
- [ ] Progress: user A cannot read user B's progress
- [ ] Nova context: skills_practiced scoped to authenticated user
- [ ] Mission FK: ownership check on exercise_version_id

### Migration Tests
- [ ] New migration applies to fresh PostgreSQL
- [ ] Down migration drops column cleanly

### Production Smoke Tests
- [ ] After P0: `GET /content/skills` returns 4
- [ ] After P2: POST submit correct → `GET /progress` shows xp=15
- [ ] After P3: Nova chat references practiced skill

---

## EXACT IMPLEMENTATION SEQUENCE

```
Step 1 (P0): Startup lifespan seeding
  Files: backend/app/main.py
  Verify: GET /content/skills returns 4

Step 2 (P2): Evidence → Progress XP
  Files: services/growth.py, content/router.py
  Verify: Submit correct exercise → progress.xp = 15

Step 3 (P1): Content-aware missions
  Files: missions/models.py, migration 0003, missions/service.py, missions/prompts.py
  Verify: Generated missions have exercise_version_id

Step 4 (P3): Nova practiced-skill context
  Files: ai/context.py, ai/nova.py
  Verify: Nova references practiced skills

Step 5: Full regression + production smoke
```

**Critical ordering:** P2 before P1. XP must work for exercise submissions before missions reference exercises meaningfully.

---

## IMPLEMENTATION STATUS: READY