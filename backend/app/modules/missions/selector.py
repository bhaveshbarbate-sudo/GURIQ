"""
Mission Selector — Phase 4B Stage 2

Deterministically selects the next target skill and exercise for a user
based on evidence-backed proficiency and prerequisite graphs.

This module is intentionally NOT wired into the mission-generation flow
yet. It is called by the integration layer in Stage 3.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Case,
    cast,
    desc,
    func,
    select,
    Integer,
    String,
)
from sqlalchemy.orm import Session

from app.modules.content.models import (
    Evidence,
    ExerciseIdentity,
    ExercisePublication,
    ExerciseSkill,
    ExerciseVersion,
    LessonIdentity,
    LessonVersion,
    SkillIdentity,
    SkillPrerequisite,
    SkillPublication,
    SkillVersion,
)
from app.modules.users.models import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Portable evidence-matched expression
# ---------------------------------------------------------------------------

def _evidence_matched_expr():
    """Return a SQLAlchemy expression that is true when
    evaluation_result.matched is exactly true.

    On SQLite, json_extract('{"matched":true}', '$.matched') yields the
    integer 1; on PostgreSQL JSONB, jsonb_extract_path_text yields the
    text 'true'.  Casting through CASE covers both dialects.
    """
    extracted = func.json_extract(Evidence.evaluation_result, "$.matched")
    return Case(
        (extracted == 1, True),
        (extracted == "true", True),
        else_=False,
    )


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TargetSkillResult:
    """Result of target-skill selection."""

    skill_identity_id: Optional[UUID] = None
    canonical_key: Optional[str] = None
    title: Optional[str] = None
    is_no_target: bool = False
    reason: Optional[str] = None


@dataclass(frozen=True)
class ExerciseResult:
    """Result of exercise selection."""

    exercise_version_id: Optional[UUID] = None
    exercise_identity_id: Optional[UUID] = None
    canonical_key: Optional[str] = None
    difficulty: Optional[str] = None
    is_no_exercise: bool = False
    reason: Optional[str] = None


@dataclass(frozen=True)
class SelectionResult:
    """Full selection result."""

    target_skill: TargetSkillResult
    exercise: ExerciseResult
    difficulty_chosen: Optional[str] = None


# ---------------------------------------------------------------------------
# Proficiency helpers
# ---------------------------------------------------------------------------

def _compute_proficiency(attempt_count: int, correct_count: int) -> Optional[float]:
    """Compute proficiency score. Returns None if fewer than 3 attempts."""
    if attempt_count < 3:
        return None
    return correct_count / attempt_count


def _difficulty_fallback_order(current: str) -> List[str]:
    """Return difficulty tiers to try, starting with current."""
    order = {
        "beginner": ["beginner", "intermediate", "advanced"],
        "intermediate": ["intermediate", "beginner", "advanced"],
        "advanced": ["advanced", "intermediate", "beginner"],
    }
    return order.get(current, ["beginner", "intermediate", "advanced"])


# ---------------------------------------------------------------------------
# Step 1: Evidence-backed skills
# ---------------------------------------------------------------------------

def _get_evidence_backed_skills(
    session: Session,
    user_id: int,
) -> Dict[UUID, Tuple[int, int]]:
    """
    Get skills with evidence-backed attempts.

    A skill is evidence-backed only when at least one authoritative
    Evidence row for the user has evaluation_result.matched exactly true
    mapped through:
        Evidence -> ExerciseVersion -> ExerciseSkill -> SkillIdentity

    Returns mapping of skill_identity_id -> (attempt_count, correct_count).
    Only skills with at least one matched evidence are included.
    attempt_count includes ALL attempts for the skill; correct_count only matched.
    """
    # First, find skill IDs that have at least one matched evidence
    matched_subq = (
        select(ExerciseSkill.skill_identity_id)
        .join(Evidence, Evidence.exercise_identity_id == ExerciseSkill.exercise_identity_id)
        .where(
            Evidence.user_id == user_id,
            _evidence_matched_expr() == True,
        )
        .distinct()
        .subquery()
    )

    # Then count ALL evidence for those skills
    stmt = (
        select(
            ExerciseSkill.skill_identity_id,
            func.count(Evidence.id).label("attempt_count"),
            func.sum(
                cast(_evidence_matched_expr(), Integer)
            ).label("correct_count"),
        )
        .join(Evidence, Evidence.exercise_identity_id == ExerciseSkill.exercise_identity_id)
        .where(
            Evidence.user_id == user_id,
            ExerciseSkill.skill_identity_id.in_(matched_subq),
        )
        .group_by(ExerciseSkill.skill_identity_id)
    )

    results: Dict[UUID, Tuple[int, int]] = {}
    for row in session.execute(stmt).all():
        if row.skill_identity_id is not None:
            results[row.skill_identity_id] = (int(row.attempt_count), int(row.correct_count or 0))

    return results


# ---------------------------------------------------------------------------
# Step 2: Prerequisite-eligible published skills
# ---------------------------------------------------------------------------

def _get_published_skill_info(session: Session) -> Dict[UUID, Tuple[str, str, object]]:
    """Return {skill_identity_id: (canonical_key, title, created_at)} for active publications."""
    stmt = (
        select(
            SkillIdentity.id,
            SkillIdentity.canonical_key,
            cast(func.json_extract(SkillVersion.content_json, "$.title"), String).label("title"),
            SkillIdentity.created_at,
        )
        .join(SkillPublication, SkillPublication.skill_identity_id == SkillIdentity.id)
        .join(SkillVersion, SkillVersion.id == SkillPublication.skill_version_id)
        .where(SkillPublication.status == "ACTIVE")
    )
    results: Dict[UUID, Tuple[str, str, object]] = {}
    for row in session.execute(stmt).all():
        if row.id is not None:
            title = row.title or ""
            results[row.id] = (row.canonical_key, title, row.created_at)
    return results


def _get_prerequisite_edges(session: Session) -> Dict[UUID, Set[UUID]]:
    """Return {skill_id: {prerequisite_id, ...}} for all prerequisites."""
    stmt = select(SkillPrerequisite.skill_identity_id, SkillPrerequisite.prerequisite_identity_id)
    results: Dict[UUID, Set[UUID]] = {}
    for row in session.execute(stmt).all():
        if row.skill_identity_id is not None and row.prerequisite_identity_id is not None:
            results.setdefault(row.skill_identity_id, set()).add(row.prerequisite_identity_id)
    return results


def _has_cycle(skill_ids: Set[UUID], prereq_map: Dict[UUID, Set[UUID]]) -> bool:
    """Detect cycles in the prerequisite subgraph restricted to skill_ids."""
    visited: Set[UUID] = set()
    rec_stack: Set[UUID] = set()

    def dfs(node: UUID) -> bool:
        visited.add(node)
        rec_stack.add(node)
        for neigh in prereq_map.get(node, set()):
            if neigh not in skill_ids:
                continue
            if neigh not in visited:
                if dfs(neigh):
                    return True
            elif neigh in rec_stack:
                return True
        rec_stack.discard(node)
        return False

    for sid in skill_ids:
        if sid not in visited:
            if dfs(sid):
                return True
    return False


def _get_prerequisite_eligible_skills(
    session: Session,
    user_id: int,
    evidence_backed: Dict[UUID, Tuple[int, int]],
) -> List[Tuple[UUID, str, str]]:
    """
    Get published skills whose prerequisites are all evidence-backed.

    Returns list of (skill_identity_id, canonical_key, title) sorted by
    canonical curriculum order (created_at ASC).
    """
    published = _get_published_skill_info(session)
    prereq_map = _get_prerequisite_edges(session)

    # Cycle detection over published skill IDs
    if published:
        if _has_cycle(set(published.keys()), prereq_map):
            logger.warning("Cycle detected in published prerequisite graph")
            return []

    eligible: List[Tuple[UUID, str, str]] = []
    for skill_id, (canonical_key, title, created_at) in published.items():
        skill_prereqs = prereq_map.get(skill_id, set())
        if not skill_prereqs:
            # Root skill — always eligible
            eligible.append((skill_id, canonical_key, title))
            continue
        # All prerequisites must be evidence-backed
        if skill_prereqs.issubset(evidence_backed.keys()):
            eligible.append((skill_id, canonical_key, title))

    # Stable sort by creation time (canonical curriculum order proxy)
    eligible.sort(key=lambda x: published[x[0]][2])
    return eligible


# ---------------------------------------------------------------------------
# Step 3: Target-skill selection
# ---------------------------------------------------------------------------

def select_target_skill(
    user: User,
    session: Session,
) -> TargetSkillResult:
    """
    Select the next target skill for the user based on proficiency.

    Algorithm:
    1. Get evidence-backed skills with proficiency scores.
    2. Get prerequisite-eligible published skills.
    3. Select earliest canonical skill with unknown proficiency.
    4. Otherwise select the lowest-proficiency eligible skill below 0.75.
    5. If every eligible skill is mastered or none exist, return no-target.
    """
    evidence_backed = _get_evidence_backed_skills(session, user.id)
    eligible = _get_prerequisite_eligible_skills(session, user.id, evidence_backed)

    if not eligible:
        return TargetSkillResult(
            is_no_target=True,
            reason="No prerequisite-eligible published skills found",
        )

    # Compute proficiency for each eligible skill
    skill_info: Dict[UUID, Dict] = {}
    for skill_id, canonical_key, title in eligible:
        attempts, correct = evidence_backed.get(skill_id, (0, 0))
        proficiency = _compute_proficiency(attempts, correct)
        skill_info[skill_id] = {
            "canonical_key": canonical_key,
            "title": title,
            "proficiency": proficiency,
            "attempt_count": attempts,
        }

    # Priority 1: unknown proficiency (fewer than 3 attempts)
    unknown = [
        (sid, info)
        for sid, info in skill_info.items()
        if info["proficiency"] is None
    ]
    if unknown:
        # Break ties by canonical curriculum order
        published = _get_published_skill_info(session)
        unknown.sort(key=lambda x: published.get(x[0], (None, None, x[0]))[2])
        best_id, best_data = unknown[0]
        return TargetSkillResult(
            skill_identity_id=best_id,
            canonical_key=best_data["canonical_key"],
            title=best_data["title"],
        )

    # Priority 2: lowest proficiency below mastery (< 0.75)
    below_mastery = [
        (sid, info)
        for sid, info in skill_info.items()
        if info["proficiency"] is not None and info["proficiency"] < 0.75
    ]
    if below_mastery:
        published = _get_published_skill_info(session)
        below_mastery.sort(key=lambda x: (x[1]["proficiency"], published.get(x[0], (None, None, x[0]))[2]))
        best_id, best_data = below_mastery[0]
        return TargetSkillResult(
            skill_identity_id=best_id,
            canonical_key=best_data["canonical_key"],
            title=best_data["title"],
        )

    # All eligible skills are mastered
    return TargetSkillResult(
        is_no_target=True,
        reason="All eligible skills are mastered (proficiency >= 0.75)",
    )


# ---------------------------------------------------------------------------
# Step 4: Exercise selection
# ---------------------------------------------------------------------------

def _get_eligible_exercises(
    session: Session,
    target_skill_id: UUID,
    difficulty: str,
) -> List[ExerciseVersion]:
    """
    Get eligible ExerciseVersions for a target skill and difficulty.

    Eligibility requires:
    - Publication status is ACTIVE
    - difficulty_explicitly_set is exactly true
    - Difficulty is a valid approved enum
    - ExerciseSkill mapping matches the selected target skill
    """
    stmt = (
        select(ExerciseVersion)
        .join(ExerciseSkill, ExerciseSkill.exercise_identity_id == ExerciseVersion.exercise_identity_id)
        .join(
            ExercisePublication,
            ExercisePublication.exercise_identity_id == ExerciseVersion.exercise_identity_id,
        )
        .where(
            ExerciseSkill.skill_identity_id == target_skill_id,
            ExerciseVersion.difficulty == difficulty,
            ExerciseVersion.difficulty_explicitly_set == True,
            ExercisePublication.status == "ACTIVE",
        )
    )

    return list(session.execute(stmt).scalars().all())


def _get_user_completed_version_ids(
    session: Session,
    user_id: int,
    exercise_identity_ids: Set[UUID],
) -> Set[UUID]:
    """Get exercise_version_ids the user has successfully completed."""
    if not exercise_identity_ids:
        return set()
    stmt = (
        select(Evidence.exercise_version_id)
        .where(
            Evidence.user_id == user_id,
            Evidence.exercise_identity_id.in_(exercise_identity_ids),
            _evidence_matched_expr() == True,
        )
    )
    return {row.exercise_version_id for row in session.execute(stmt).all()}


def select_exercise(
    user: User,
    target_skill_id: UUID,
    session: Session,
    target_difficulty: Optional[str] = None,
) -> ExerciseResult:
    """
    Select an exercise version for the target skill.

    Uses difficulty fallback:
    - Beginner: beginner -> intermediate -> advanced
    - Intermediate: intermediate -> beginner -> advanced
    - Advanced: advanced -> intermediate -> beginner
    """
    if target_difficulty:
        fallback_order = _difficulty_fallback_order(target_difficulty)
    else:
        fallback_order = ["beginner", "intermediate", "advanced"]

    all_candidates: List[Tuple[ExerciseVersion, str]] = []
    used_version_ids: Set[UUID] = set()

    for difficulty in fallback_order:
        versions = _get_eligible_exercises(session, target_skill_id, difficulty)
        versions = [v for v in versions if v.id not in used_version_ids]

        if not versions:
            continue

        exercise_ids = {v.exercise_identity_id for v in versions}
        completed = _get_user_completed_version_ids(session, user.id, exercise_ids)

        # Rank: prefer unmatched lesson, then not-completed
        ranked: List[Tuple[ExerciseVersion, int]] = []
        for version in versions:
            score = 0
            if version.lesson_version_ref is not None:
                score += 1000
            if version.id not in completed:
                score += 100
            ranked.append((version, score))

        # Stable sort: score DESC, canonical_hash ASC, version_number DESC, id ASC
        ranked.sort(
            key=lambda x: (-x[1], x[0].canonical_hash, -x[0].version_number, str(x[0].id))
        )

        if ranked:
            best_version, _ = ranked[0]
            used_version_ids.add(best_version.id)
            all_candidates.append((best_version, difficulty))

    if not all_candidates:
        return ExerciseResult(
            is_no_exercise=True,
            reason="No eligible exercises found for target skill",
        )

    best_version, chosen_difficulty = all_candidates[0]
    identity = session.query(ExerciseIdentity).filter(
        ExerciseIdentity.id == best_version.exercise_identity_id
    ).first()

    return ExerciseResult(
        exercise_version_id=best_version.id,
        exercise_identity_id=best_version.exercise_identity_id,
        canonical_key=identity.canonical_key if identity else None,
        difficulty=chosen_difficulty,
    )


def select_next(
    user: User,
    session: Session,
    preferred_difficulty: Optional[str] = None,
) -> SelectionResult:
    """
    Main entry point: select next target skill and exercise.

    Returns a SelectionResult with the selected target skill and exercise.
    Not wired into mission generation yet (Stage 3).
    """
    target = select_target_skill(user, session)

    if target.is_no_target:
        return SelectionResult(
            target_skill=target,
            exercise=ExerciseResult(
                is_no_exercise=True,
                reason="No target skill selected",
            ),
        )

    exercise = select_exercise(
        user,
        target.skill_identity_id,
        session,
        target_difficulty=preferred_difficulty,
    )

    return SelectionResult(
        target_skill=target,
        exercise=exercise,
        difficulty_chosen=exercise.difficulty,
    )


__all__ = [
    "SelectionResult",
    "TargetSkillResult",
    "ExerciseResult",
    "select_target_skill",
    "select_exercise",
    "select_next",
]
