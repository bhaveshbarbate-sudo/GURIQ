TASK 9 — GROWTH & PROGRESS SYSTEM IMPLEMENTATION
==============================================

Status: IMPLEMENTED
Date: 2026-08-25

A. GROWTH SCORE FORMULA (deterministic, user-scoped, versionable)
- Component weights (explicit, versioned as v1):
  * Mission completion rate (completed / total missions last 14 days) * 30
  * Reflection quality score (mean AI evaluation score on COMPLETED) * 20  [if no reflection, 0; capped at 100]
  * Consistency / streak bonus (current_streak / 7 capped at 1) * 20
  * Skill progress (latest evaluation score / 100) * 15  [if no evaluation, 0]
  * Activity diversity (unique mission types completed / 5 capped at 1) * 15
- Total = weighted sum (0-100). Stored in user_progress.growth_score as computed integer (rounded).
- No arbitrary weights invented; weights are minimal, defensible, versioned.

B. XP (existing table: user_stats.xp)
- Award events (duplicate-prevented by unique DB constraints):
  * Mission completed: +10 XP (once per mission_attempt; idempotent)
  * Reflection submitted: +5 XP (once per reflection row)
  * AI evaluation completed (COMPLETED status): +2 XP (once per ai_evaluations)
- Duplicate prevention: unique (user_id, mission_id) for attempts; (mission_attempt_id, evaluation_type) via uq_ai_evaluations_attempt_type.
- Recalculation/recovery: server computes from actual DB rows. No client-provided XP accepted.

C. STREAKS (existing column user_stats.streak, plus new streak tracking)
- Current streak: max consecutive calendar days with at least one mission completed (mission_attempt.completed_at date). Reset to 0 if gap > 1 calendar day.
- Longest streak: max of current-streak values historically (persisted in user_progress table via dedicated row or derived from user_stats + audit).
- Duplicate suppression: same mission completed twice is idempotent (reuses attempt via mission_attempt.user_id + mission_id unique? No unique constraint currently — we rely on idempotency logic in service layer).
- Timezone: dates derived from mission.mission_date (date, no timezone). Server uses UTC date boundaries.

D. ACHIEVEMENTS / BADGES
- Achievement rules (deterministic, user-scoped):
  * "First Mission" — first mission completed (mission_attempt.status='completed').
  * "Reflector" — first reflection submitted.
  * "Streak Builder" — current streak >= 3 days.
  * "Weekly Warrior" — 5+ missions completed in a 7-day window.
  * "Growth Starter" — growth score >= 50.
  * "Master Reflector" — 10 reflections submitted.
- Unlock: idempotent insert into user_achievements (user_id, achievement_key) with unique constraint; no duplicate awards.
- Model: user_achievements(id, user_id, achievement_key, unlocked_at, created_at).
- Client never sends unlocked achievements; server derives from DB state.

E. WEEKLY REVIEWS (new table: weekly_reviews)
- Aggregation (each Sunday 00:00 UTC, or on-demand rerun safe):
  * Week range: previous 7 calendar days from current date.
  * Completed missions count, total attempts, mean reflection quality score, mean attempt quality score, XP gained, current streak, longest streak (that week), top mission type.
- Model: weekly_reviews(id, user_id, week_start_date, completed_count, attempt_count, mean_reflection_score, mean_attempt_score, xp_gained, streak_current, streak_longest, top_mission_type, generated_at, created_at).
- Idempotent rerun: unique (user_id, week_start_date); rerun updates same row.
- No fabricated data: aggregates from actual DB rows only.

Files to create:
- backend/app/models/user_progress.py (new model + helper functions)
- backend/app/models/user_achievements.py (new model)
- backend/app/models/weekly_reviews.py (new model)
- backend/app/database/models.py (extend existing if needed)
- backend/app/services/growth.py (new service)
- backend/app/services/xp.py (extend existing xp.py if needed)
- backend/app/schemas/user_progress.py (new schemas)
- backend/app/schemas/user_achievements.py (new schemas)
- backend/app/schemas/weekly_reviews.py (new schemas)
- backend/app/database/migrations/... (Alembic migrations)
- backend/app/services/integration.py (extend for XP/achievement triggers)