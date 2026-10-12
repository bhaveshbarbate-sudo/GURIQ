"""Canonical Seed Structure for GURIQ Content Foundation

Phase 1: Idempotent, deterministic seeding of the skill -> lesson -> exercise
graph with dependency-hash propagation.

Key properties:
- Deterministic hashing: SHA256 over JSON with sort_keys=True
- Idempotent: re-running creates no duplicate versions (hash equality short-circuits)
- Dependency propagation:
    skill   -> (prerequisites hashes)
    lesson  -> skill_version_refs  (published skill version hashes)
    exercise-> skill_version_refs + lesson_version_ref (hash of lesson version)
- Concurrency safe: advisory lock per canonical identity
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.content import persistence
from app.modules.content.models import (
    ExerciseIdentity,
    ExercisePublication,
    ExerciseSkill,
    ExerciseVersion,
    LessonConcept,
    LessonIdentity,
    LessonPublication,
    LessonSkill,
    LessonVersion,
    SkillIdentity,
    SkillPublication,
    SkillPrerequisite,
    SkillVersion,
)
from app.modules.content.schemas import ExerciseContent, LessonContent, SkillContent


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Canonical hashing
# ---------------------------------------------------------------------------

def canonical_hash(content: Dict[str, Any], dependencies: Optional[Dict[str, Any]] = None, content_type: Optional[str] = None) -> str:
    """Deterministic SHA256 over canonical JSON.

    sort_keys=True guarantees identical output for logically identical dicts
    regardless of insertion order.
    """
    payload = {
        "content": content,
        "dependencies": dependencies or {},
    }
    if content_type:
        payload["content_type"] = content_type
    encoded = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Advisory lock (concurrency safety)
# ---------------------------------------------------------------------------

def _advisory_lock_key(namespace: str, canonical_key: str) -> int:
    """Deterministic 63-bit-safe advisory lock key for a canonical identity."""
    digest = hashlib.sha256(f"{namespace}:{canonical_key}".encode("utf-8")).hexdigest()
    return int(digest[:15], 16)


def advisory_lock(session: Session, namespace: str, canonical_key: str) -> int:
    """Acquire a transaction-scoped advisory lock for a canonical identity.

    On SQLite (local dev / tests) pg_advisory_xact_lock is unavailable, so we
    fall back to a Python-level no-op. The seed remains idempotent via hash
    equality checks regardless.
    """
    key = _advisory_lock_key(namespace, canonical_key)
    try:
        session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
    except Exception:
        # SQLite or non-Postgres backend: hash-based idempotency is the guard.
        logger.debug("Advisory lock unavailable for %s:%s; relying on hash idempotency.", namespace, canonical_key)
    return key


# ---------------------------------------------------------------------------
# Canonical seed data
# ---------------------------------------------------------------------------

CANONICAL_SKILLS: List[Dict[str, Any]] = [
    {
        "canonical_key": "skill:variables_data_types",
        "title": "Variables and Data Types",
        "description": "Declare variables and select appropriate data types for values.",
        "prerequisites": [],
        "concepts": ["concept:variable_declaration", "concept:primitive_types"],
    },
    {
        "canonical_key": "skill:expressions_operators",
        "title": "Expressions and Operators",
        "description": "Compose expressions using arithmetic, comparison, and logical operators.",
        "prerequisites": ["skill:variables_data_types"],
        "concepts": ["concept:operator_precedence"],
    },
    {
        "canonical_key": "skill:control_flow",
        "title": "Control Flow",
        "description": "Direct program execution using conditionals and loops.",
        "prerequisites": ["skill:expressions_operators"],
        "concepts": ["concept:branching", "concept:iteration"],
    },
    {
        "canonical_key": "skill:functions",
        "title": "Functions and Modularity",
        "description": "Decompose problems into reusable, testable function units.",
        "prerequisites": ["skill:control_flow"],
        "concepts": ["concept:function_decomposition"],
    },
    {
        "canonical_key": "skill:lists_iteration",
        "title": "Lists and Iteration",
        "description": "Work with collections of data using lists and iteration patterns.",
        "prerequisites": ["skill:functions"],
        "concepts": ["concept:list_operations", "concept:for_loops"],
    },
    {
        "canonical_key": "skill:strings_text",
        "title": "Strings and Text Processing",
        "description": "Manipulate and process text data using string methods and formatting.",
        "prerequisites": ["skill:lists_iteration"],
        "concepts": ["concept:string_methods", "concept:text_formatting"],
    },
    {
        "canonical_key": "skill:dictionaries",
        "title": "Dictionaries and Data Structures",
        "description": "Store and retrieve key-value pairs using dictionaries and nested structures.",
        "prerequisites": ["skill:strings_text"],
        "concepts": ["concept:key_value_pairs", "concept:nested_data"],
    },
    {
        "canonical_key": "skill:file_handling",
        "title": "File Handling",
        "description": "Read from and write to files for persistent data storage.",
        "prerequisites": ["skill:dictionaries"],
        "concepts": ["concept:file_io", "concept:error_handling"],
    },
    {
        "canonical_key": "skill:error_handling",
        "title": "Error Handling",
        "description": "Anticipate and manage exceptions using try-except blocks and custom error types.",
        "prerequisites": ["skill:file_handling"],
        "concepts": ["concept:exception_types", "concept:try_except"],
    },
    {
        "canonical_key": "skill:oop",
        "title": "Object-Oriented Programming",
        "description": "Model real-world entities using classes, objects, inheritance, and polymorphism.",
        "prerequisites": ["skill:error_handling"],
        "concepts": ["concept:classes_objects", "concept:inheritance_polymorphism"],
    },
    {
        "canonical_key": "skill:modules_packages",
        "title": "Modules and Packages",
        "description": "Organize code into reusable modules and packages for better maintainability.",
        "prerequisites": ["skill:oop"],
        "concepts": ["concept:import_export", "concept:package_structure"],
    },
    {
        "canonical_key": "skill:testing_debugging",
        "title": "Testing and Debugging",
        "description": "Write tests to verify code behavior and use debugging tools to find issues.",
        "prerequisites": ["skill:modules_packages"],
        "concepts": ["concept:unit_testing", "concept:debugging_strategies"],
    },
]

CANONICAL_LESSONS: List[Dict[str, Any]] = [
    {
        "canonical_key": "lesson:variables_data_types_intro",
        "title": "Introducing Variables and Data Types",
        "description": "Learn how values are stored and how types constrain what is valid.",
        "skills": ["skill:variables_data_types"],
        "concepts": ["concept:variable_declaration", "concept:primitive_types"],
    },
    {
        "canonical_key": "lesson:expressions_operators_intro",
        "title": "Expressions and Operator Precedence",
        "description": "Combine values into expressions and reason about evaluation order.",
        "skills": ["skill:expressions_operators"],
        "concepts": ["concept:operator_precedence"],
    },
    {
        "canonical_key": "lesson:control_flow_intro",
        "title": "Branching and Iteration",
        "description": "Control execution paths with conditionals and loops.",
        "skills": ["skill:control_flow"],
        "concepts": ["concept:branching", "concept:iteration"],
    },
    {
        "canonical_key": "lesson:functions_intro",
        "title": "Decomposing Problems into Functions",
        "description": "Turn a specification into small, composable function units.",
        "skills": ["skill:functions"],
        "concepts": ["concept:function_decomposition"],
    },
    {
        "canonical_key": "lesson:lists_iteration_intro",
        "title": "Working with Lists",
        "description": "Learn to create, modify, and iterate over lists for data processing.",
        "skills": ["skill:lists_iteration"],
        "concepts": ["concept:list_creation", "concept:list_methods", "concept:list_iteration"],
    },
    {
        "canonical_key": "lesson:strings_text_intro",
        "title": "String Manipulation Basics",
        "description": "Introduction to string methods, concatenation, and text formatting.",
        "skills": ["skill:strings_text"],
        "concepts": ["concept:string_length", "concept:string_indexing", "concept:string_slicing"],
    },
    {
        "canonical_key": "lesson:dictionaries_intro",
        "title": "Introduction to Dictionaries",
        "description": "Learn to create dictionaries, access values, and use common dictionary methods.",
        "skills": ["skill:dictionaries"],
        "concepts": ["concept:dict_creation", "concept:dict_access", "concept:dict_methods"],
    },
    {
        "canonical_key": "lesson:file_handling_intro",
        "title": "File I/O Basics",
        "description": "Learn to read from and write to files using Python's file handling capabilities.",
        "skills": ["skill:file_handling"],
        "concepts": ["concept:file_open", "concept:file_read", "concept:file_write"],
    },
    {
        "canonical_key": "lesson:error_handling_intro",
        "title": "Handling Exceptions",
        "description": "Introduction to try-except blocks, catching specific exceptions, and raising custom errors.",
        "skills": ["skill:error_handling"],
        "concepts": ["concept:try_except", "concept:specific_exceptions", "concept:custom_errors"],
    },
    {
        "canonical_key": "lesson:oop_intro",
        "title": "Object-Oriented Programming Basics",
        "description": "Introduction to classes, objects, methods, and attributes in Python.",
        "skills": ["skill:oop"],
        "concepts": ["concept:class_definition", "concept:object_instantiation", "concept:method_definition"],
    },
    {
        "canonical_key": "lesson:modules_packages_intro",
        "title": "Modules and Packages Introduction",
        "description": "Learn to organize code into modules and packages for better code organization and reuse.",
        "skills": ["skill:modules_packages"],
        "concepts": ["concept:module_creation", "concept:package_creation", "concept:import_statements"],
    },
    {
        "canonical_key": "lesson:testing_debugging_intro",
        "title": "Testing and Debugging Basics",
        "description": "Introduction to writing tests and using debugging tools to verify code behavior.",
        "skills": ["skill:testing_debugging"],
        "concepts": ["concept:assert_statements", "concept:test_functions", "concept:debugging_tools"],
    },
]

CANONICAL_EXERCISES: List[Dict[str, Any]] = [
    {
        "canonical_key": "exercise:variables_data_types_type_choice",
        "title": "Choosing the Right Data Type",
        "prompt": "Which data type best represents a whole number that can be negative?",
        "type": "multiple_choice",
        "options": [
            {"index": 0, "label": "int"},
            {"index": 1, "label": "float"},
            {"index": 2, "label": "bool"},
            {"index": 3, "label": "str"},
        ],
        "correct_answer": {"indices": [0]},
        "skills": ["skill:variables_data_types"],
        "lesson": "lesson:variables_data_types_intro",
        "difficulty": "beginner",
    },
    {
        "canonical_key": "exercise:expressions_operators_precedence",
        "title": "Evaluating an Expression",
        "prompt": "What is the value of 2 + 3 * 4? Answer with the number only.",
        "type": "exact_short_answer",
        "correct_answer": {"value": "14"},
        "normalization": "trim_case_unicode",
        "skills": ["skill:expressions_operators"],
        "lesson": "lesson:expressions_operators_intro",
        "difficulty": "beginner",
    },
    {
        "canonical_key": "exercise:control_flow_keywords",
        "title": "Identifying Loop Concepts",
        "prompt": "Describe in one sentence what a loop does and why you would use one.",
        "type": "keyword_criteria",
        "keywords": ["loop", "repeat", "iterate"],
        "mode": "any",
        "normalization": "trim_case_unicode",
        "skills": ["skill:control_flow"],
        "lesson": "lesson:control_flow_intro",
        "difficulty": "beginner",
    },
    {
        "canonical_key": "exercise:functions_decomposition_keywords",
        "title": "Explaining Function Decomposition",
        "prompt": "Why do we split large problems into smaller functions?",
        "type": "keyword_criteria",
        "keywords": ["test", "reuse", "readable"],
        "mode": "weighted",
        "normalization": "trim_case_unicode",
        "skills": ["skill:functions"],
        "lesson": "lesson:functions_intro",
        "difficulty": "intermediate",
    },
    {
        "canonical_key": "exercise:lists_iteration_basic",
        "title": "Basic List Operations",
        "prompt": "Create a list with the numbers 1, 2, 3, 4, 5 and then print the third element.",
        "type": "exact_short_answer",
        "correct_answer": {"value": "3"},
        "normalization": "trim_case_unicode",
        "skills": ["skill:lists_iteration"],
        "lesson": "lesson:lists_iteration_intro",
        "difficulty": "intermediate",
    },
    {
        "canonical_key": "exercise:string_manipulation",
        "title": "String Manipulation Practice",
        "prompt": "Given the string 'hello world', convert it to uppercase.",
        "type": "exact_short_answer",
        "correct_answer": {"value": "HELLO WORLD"},
        "normalization": "trim_case_unicode",
        "skills": ["skill:strings_text"],
        "lesson": "lesson:strings_text_intro",
        "difficulty": "intermediate",
    },
    {
        "canonical_key": "exercise:dictionary_access",
        "title": "Accessing Dictionary Values",
        "prompt": "Given the dictionary {'name': 'Alice', 'age': 25}, what is the value for the key 'name'?",
        "type": "exact_short_answer",
        "correct_answer": {"value": "Alice"},
        "normalization": "trim_case_unicode",
        "skills": ["skill:dictionaries"],
        "lesson": "lesson:dictionaries_intro",
        "difficulty": "intermediate",
    },
    {
        "canonical_key": "exercise:file_read_write",
        "title": "File Read and Write Practice",
        "prompt": "Write the text 'Hello, File!' to a file named 'output.txt'.",
        "type": "keyword_criteria",
        "keywords": ["write", "file", "text"],
        "mode": "any",
        "normalization": "trim_case_unicode",
        "skills": ["skill:file_handling"],
        "lesson": "lesson:file_handling_intro",
        "difficulty": "intermediate",
    },
    {
        "canonical_key": "exercise:exception_handling",
        "title": "Basic Exception Handling",
        "prompt": "Write a try-except block that catches a ValueError and prints 'Invalid input'.",
        "type": "keyword_criteria",
        "keywords": ["try", "except", "ValueError", "print"],
        "mode": "all",
        "normalization": "trim_case_unicode",
        "skills": ["skill:error_handling"],
        "lesson": "lesson:error_handling_intro",
        "difficulty": "advanced",
    },
    {
        "canonical_key": "exercise:class_creation",
        "title": "Creating a Simple Class",
        "prompt": "Create a class named 'Person' with an __init__ method that takes name and age parameters.",
        "type": "keyword_criteria",
        "keywords": ["class", "Person", "__init__", "self", "name", "age"],
        "mode": "all",
        "normalization": "trim_case_unicode",
        "skills": ["skill:oop"],
        "lesson": "lesson:oop_intro",
        "difficulty": "advanced",
    },
    {
        "canonical_key": "exercise:module_import",
        "title": "Importing and Using Modules",
        "prompt": "Import the math module and use it to calculate the square root of 16.",
        "type": "exact_short_answer",
        "correct_answer": {"value": "4.0"},
        "normalization": "trim_case_unicode",
        "skills": ["skill:modules_packages"],
        "lesson": "lesson:modules_packages_intro",
        "difficulty": "advanced",
    },
    {
        "canonical_key": "exercise:basic_testing",
        "title": "Writing a Simple Test",
        "prompt": "Write a test function that checks if 2 + 2 equals 4 using assert.",
        "type": "keyword_criteria",
        "keywords": ["def", "test", "assert", "=="],
        "mode": "all",
        "normalization": "trim_case_unicode",
        "skills": ["skill:testing_debugging"],
        "lesson": "lesson:testing_debugging_intro",
        "difficulty": "advanced",
    },
]


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------

def _identity_for(session: Session, model, canonical_key: str):
    return session.query(model).filter(model.canonical_key == canonical_key).first()


def _ensure_identity(session: Session, model, canonical_key: str, slug: str, **kwargs):
    """Fetch or create an identity row. Deterministic UUIDv5 so concurrent
    creators collide on the same primary key rather than creating duplicates."""
    existing = _identity_for(session, model, canonical_key)
    if existing is not None:
        return existing, False

    import uuid

    identity_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}")
    identity = model(id=identity_id, canonical_key=canonical_key, slug=slug)
    # Set any additional attributes provided via kwargs
    for key, value in kwargs.items():
        setattr(identity, key, value)
    session.add(identity)
    session.flush()
    return identity, True


def _published_version(session: Session, model, publication_model, identity_id):
    """Return the currently published version for an identity, if any."""
    pub = session.query(publication_model).filter(
        publication_model.status == "ACTIVE",
        getattr(publication_model, f"{model.__tablename__.split('_version')[0]}_identity_id") == identity_id,
    ).first()
    if pub is None:
        return None
    version_col = {
        "skill_version": "skill_version_id",
        "lesson_version": "lesson_version_id",
        "exercise_version": "exercise_version_id",
    }[model.__tablename__]
    return session.query(model).filter(model.id == getattr(pub, version_col)).first()


def _count_versions(session: Session, model, identity_col, identity_id) -> int:
    return session.query(model).filter(getattr(model, identity_col) == identity_id).count()


def _latest_version(session: Session, model, identity_col, identity_id):
    return (
        session.query(model)
        .filter(getattr(model, identity_col) == identity_id)
        .order_by(model.version_number.desc())
        .first()
    )


def _slugify(title: str) -> str:
    return title.strip().lower().replace(" ", "-")


# ---------------------------------------------------------------------------
# Skill seeding (no skill dependencies)
# ---------------------------------------------------------------------------

def seed_skills(session: Session, system_user) -> Dict[str, Any]:
    """Seed canonical skills. Idempotent via canonical_hash equality.

    Returns {"created": int, "updated": int, "hashes": {canonical_key: hash}}
    """
    created = 0
    updated = 0
    hashes: Dict[str, str] = {}

    for spec in CANONICAL_SKILLS:
        canonical_key = spec["canonical_key"]
        advisory_lock(session, "skill", canonical_key)

        identity, identity_new = _ensure_identity(
            session, SkillIdentity, canonical_key, _slugify(spec["title"])
        )

        content = SkillContent(
            title=spec["title"],
            description=spec["description"],
            prerequisites=spec.get("prerequisites", []),
            concepts=spec.get("concepts", []),
        )
        content_json = content.model_dump()

        # Resolve prerequisite hashes (dependencies propagate)
        prereq_hashes: Dict[str, str] = {}
        for prereq_key in spec.get("prerequisites", []):
            prereq_identity = _identity_for(session, SkillIdentity, prereq_key)
            if prereq_identity is not None:
                latest = _latest_version(session, SkillVersion, "skill_identity_id", prereq_identity.id)
                if latest is not None:
                    prereq_hashes[prereq_key] = latest.canonical_hash

        dependencies = {"prerequisites": prereq_hashes}
        new_hash = canonical_hash(content_json, dependencies, content_type="skill")

        latest = _latest_version(session, SkillVersion, "skill_identity_id", identity.id)
        if latest is not None and latest.canonical_hash == new_hash:
            hashes[canonical_key] = new_hash
            continue

        version_number = (latest.version_number + 1) if latest else 1
        import uuid

        version = SkillVersion(
            id=uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}:v{version_number}"),
            skill_identity_id=identity.id,
            version_number=version_number,
            canonical_hash=new_hash,
            content_json=content_json,
            dependency_hashes=dependencies,
        )
        session.add(version)

        # Replace prerequisite edges (immutable versions, mutable graph edges)
        session.query(SkillPrerequisite).filter(
            SkillPrerequisite.skill_identity_id == identity.id
        ).delete(synchronize_session=False)
        for prereq_key in spec.get("prerequisites", []):
            prereq_identity = _identity_for(session, SkillIdentity, prereq_key)
            if prereq_identity is not None and prereq_identity.id != identity.id:
                session.add(SkillPrerequisite(
                    skill_identity_id=identity.id,
                    prerequisite_identity_id=prereq_identity.id,
                ))

        # Publish this version (retire previous ACTIVE, set new ACTIVE)
        _publish(session, SkillPublication, "skill_identity_id", "skill_version_id", identity.id, version.id)

        hashes[canonical_key] = new_hash
        if latest is None:
            created += 1
        else:
            updated += 1

    session.flush()
    return {"created": created, "updated": updated, "hashes": hashes}


# ---------------------------------------------------------------------------
# Publication helper
# ---------------------------------------------------------------------------

def _publish(
    session: Session,
    publication_model,
    identity_col: str,
    version_col: str,
    identity_id,
    version_id,
) -> None:
    """Atomically retire the current ACTIVE publication and insert a new one."""
    current = session.query(publication_model).filter(
        getattr(publication_model, identity_col) == identity_id,
        publication_model.status == "ACTIVE",
    ).first()

    if current is not None:
        if getattr(current, version_col) == version_id:
            return  # already active; nothing to do
        current.status = "RETIRED"
        current.retired_at = datetime.utcnow()

    session.add(publication_model(
        id=__import__("uuid").uuid4(),
        **{identity_col: identity_id, version_col: version_id, "status": "ACTIVE"},
        activated_at=datetime.utcnow(),
    ))


# ---------------------------------------------------------------------------
# Lesson seeding (depends on skill version hashes)
# ---------------------------------------------------------------------------

def seed_lessons(session: Session, system_user) -> Dict[str, Any]:
    """Seed canonical lessons. Propagates skill_version_refs from published
    skill versions into the lesson's canonical hash."""
    created = 0
    updated = 0
    hashes: Dict[str, str] = {}

    for spec in CANONICAL_LESSONS:
        canonical_key = spec["canonical_key"]
        advisory_lock(session, "lesson", canonical_key)

        identity, _ = _ensure_identity(
            session, LessonIdentity, canonical_key, _slugify(spec["title"])
        )

        content = LessonContent(
            title=spec["title"],
            description=spec["description"],
            skills=spec.get("skills", []),
            concepts=spec.get("concepts", []),
        )
        content_json = content.model_dump()

        # Collect skill version refs (canonical_key -> version hash)
        skill_version_refs: List[Dict[str, str]] = []
        for skill_key in spec.get("skills", []):
            skill_identity = _identity_for(session, SkillIdentity, skill_key)
            if skill_identity is None:
                continue
            pub_version = _published_version(session, SkillVersion, SkillPublication, skill_identity.id)
            if pub_version is not None:
                skill_version_refs.append({
                    "skill_canonical_key": skill_key,
                    "skill_identity_id": str(skill_identity.id),
                    "skill_version_id": str(pub_version.id),
                    "canonical_hash": pub_version.canonical_hash,
                })

        dependencies = {"skills": skill_version_refs}
        new_hash = canonical_hash(content_json, dependencies, content_type="lesson")

        latest = _latest_version(session, LessonVersion, "lesson_identity_id", identity.id)
        if latest is not None and latest.canonical_hash == new_hash:
            hashes[canonical_key] = new_hash
            continue

        version_number = (latest.version_number + 1) if latest else 1
        import uuid

        version = LessonVersion(
            id=uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}:v{version_number}"),
            lesson_identity_id=identity.id,
            version_number=version_number,
            canonical_hash=new_hash,
            content_json=content_json,
            skill_version_refs=skill_version_refs,
            concept_refs=spec.get("concepts", []),
            dependency_hashes=dependencies,
        )
        session.add(version)

        # Rebuild skill links
        session.query(LessonSkill).filter(LessonSkill.lesson_identity_id == identity.id).delete(
            synchronize_session=False
        )
        for skill_key in spec.get("skills", []):
            skill_identity = _identity_for(session, SkillIdentity, skill_key)
            if skill_identity is not None:
                session.add(LessonSkill(
                    lesson_identity_id=identity.id,
                    skill_identity_id=skill_identity.id,
                    role="PRIMARY",
                ))

        _publish(session, LessonPublication, "lesson_identity_id", "lesson_version_id", identity.id, version.id)

        hashes[canonical_key] = new_hash
        if latest is None:
            created += 1
        else:
            updated += 1

    session.flush()
    return {"created": created, "updated": updated, "hashes": hashes}


# ---------------------------------------------------------------------------
# Exercise seeding (depends on skill version hashes + lesson version ref)
# ---------------------------------------------------------------------------

def seed_exercises(session: Session, system_user) -> Dict[str, Any]:
    """Seed canonical exercises. Propagates skill_version_refs and a single
    lesson_version_ref into the exercise's canonical hash."""
    created = 0
    updated = 0
    hashes: Dict[str, str] = {}

    for spec in CANONICAL_EXERCISES:
        canonical_key = spec["canonical_key"]
        advisory_lock(session, "exercise", canonical_key)

        identity, _ = _ensure_identity(
            session, ExerciseIdentity, canonical_key, _slugify(spec["title"]), exercise_type=spec["type"]
        )

        # Resolve lesson identity
        lesson_identity = None
        lesson_key = spec.get("lesson")
        if lesson_key:
            lesson_identity = _identity_for(session, LessonIdentity, lesson_key)
            if lesson_identity is not None:
                identity.lesson_identity_id = lesson_identity.id

        # Difficulty is required in the spec - no default
        if "difficulty" not in spec:
            raise ValueError("missing required 'difficulty' field in exercise spec")
        content = ExerciseContent(
            prompt=spec["prompt"],
            type=spec["type"],
            options=spec.get("options"),
            correct_answer=spec.get("correct_answer"),
            normalization=spec.get("normalization"),
            keywords=spec.get("keywords"),
            mode=spec.get("mode"),
            skills=spec.get("skills", []),
            lesson=lesson_key,
            difficulty=spec["difficulty"],
        )
        content_json = content.model_dump()

        # Collect skill version refs
        skill_version_refs: List[Dict[str, str]] = []
        for skill_key in spec.get("skills", []):
            skill_identity = _identity_for(session, SkillIdentity, skill_key)
            if skill_identity is None:
                continue
            pub_version = _published_version(session, SkillVersion, SkillPublication, skill_identity.id)
            if pub_version is not None:
                skill_version_refs.append({
                    "skill_canonical_key": skill_key,
                    "skill_identity_id": str(skill_identity.id),
                    "skill_version_id": str(pub_version.id),
                    "canonical_hash": pub_version.canonical_hash,
                })

        # Resolve lesson version ref (hash of the currently published lesson version)
        lesson_version_ref = None
        if lesson_identity is not None:
            pub_lesson = _published_version(session, LessonVersion, LessonPublication, lesson_identity.id)
            if pub_lesson is not None:
                lesson_version_ref = pub_lesson.id  # Keep as UUID object for the column
                dependencies = {"skills": skill_version_refs, "lesson_version": pub_lesson.canonical_hash}
            else:
                dependencies = {"skills": skill_version_refs, "lesson_version": None}
        else:
            dependencies = {"skills": skill_version_refs, "lesson_version": None}

        new_hash = canonical_hash(content_json, dependencies)

        latest = _latest_version(session, ExerciseVersion, "exercise_identity_id", identity.id)
        if latest is not None and latest.canonical_hash == new_hash:
            hashes[canonical_key] = new_hash
            continue

        version_number = (latest.version_number + 1) if latest else 1
        import uuid

        version = ExerciseVersion(
            id=uuid.uuid5(uuid.NAMESPACE_DNS, f"guriq.content.{canonical_key}:v{version_number}"),
            exercise_identity_id=identity.id,
            version_number=version_number,
            canonical_hash=new_hash,
            content_json=content_json,
            solution_data=spec.get("correct_answer", {}),
            skill_version_refs=skill_version_refs,
            lesson_version_ref=lesson_version_ref,
            dependency_hashes=dependencies,
            difficulty=spec.get("difficulty", "beginner"),
            difficulty_explicitly_set=True,
            difficulty_set_at=datetime.utcnow(),
        )
        session.add(version)

        # Rebuild exercise-skill links
        session.query(ExerciseSkill).filter(ExerciseSkill.exercise_identity_id == identity.id).delete(
            synchronize_session=False
        )
        for skill_key in spec.get("skills", []):
            skill_identity = _identity_for(session, SkillIdentity, skill_key)
            if skill_identity is not None:
                session.add(ExerciseSkill(
                    exercise_identity_id=identity.id,
                    skill_identity_id=skill_identity.id,
                ))

        _publish(session, ExercisePublication, "exercise_identity_id", "exercise_version_id", identity.id, version.id)

        hashes[canonical_key] = new_hash
        if latest is None:
            created += 1
        else:
            updated += 1

    session.flush()
    return {"created": created, "updated": updated, "hashes": hashes}


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def seed_structure(session: Session = None) -> Dict[str, Any]:
    """Seed the full skill -> lesson -> exercise graph.

    Order matters: skills first, then lessons (depend on skill hashes),
    then exercises (depend on both skill and lesson hashes).

    Returns a summary dict with created/updated counts per layer.
    """
    from app.database.session import SessionLocal

    own_session = session is None
    if own_session:
        session = SessionLocal()

    try:
        skills = seed_skills(session, None)
        lessons = seed_lessons(session, None)
        exercises = seed_exercises(session, None)

        session.commit()

        return {
            "skills": {"created": skills["created"], "updated": skills["updated"]},
            "lessons": {"created": lessons["created"], "updated": lessons["updated"]},
            "exercises": {"created": exercises["created"], "updated": exercises["updated"]},
            "total_created": skills["created"] + lessons["created"] + exercises["created"],
            "total_updated": skills["updated"] + lessons["updated"] + exercises["updated"],
            "hashes": {
                "skills": skills["hashes"],
                "lessons": lessons["hashes"],
                "exercises": exercises["hashes"],
            },
        }
    except Exception as exc:
        session.rollback()
        logger.exception("Seed failed")
        raise
    finally:
        if own_session:
            session.close()


__all__ = [
    "canonical_hash",
    "advisory_lock",
    "seed_structure",
    "seed_skills",
    "seed_lessons",
    "seed_exercises",
    "CANONICAL_SKILLS",
    "CANONICAL_LESSONS",
    "CANONICAL_EXERCISES",
]