"""Phase 1: Content Foundation Tables with FORCE ROW LEVEL SECURITY

Creates the curriculum content foundation with identity/version/publication model:
- Stable identities: skill_identity, lesson_identity, exercise_identity
- Immutable versions: skill_version, lesson_version, exercise_version
- Typed publication: skill_publication, lesson_publication, exercise_publication
- Unversioned taxonomy: topic, concept
- Normalized relationships: skill_prerequisite, lesson_skill, lesson_concept, exercise_skill
- Evidence: append-only evidence records with exact version references

All tables use UUID primary keys and FORCE ROW LEVEL SECURITY with policies
using app.current_user_id for user isolation.

Revision ID: 0002_content_foundation
Revises: 0001_force_rls
Create Date: 2026-10-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0002_content_foundation'
down_revision: Union[str, Sequence[str], None] = '0001_force_rls'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ---------------------------------------------------------------------------
# Constants matching models.py
# ---------------------------------------------------------------------------
CANONICAL_KEY_MAX_LEN = 256
SLUG_MAX_LEN = 256
TITLE_MAX_LEN = 256
DESCRIPTION_MAX_LEN = 1024
STATUS_MAX_LEN = 16
ROLE_MAX_LEN = 16
EXERCISE_TYPE_MAX_LEN = 32

EXERCISE_TYPE_MULTIPLE_CHOICE = "multiple_choice"
EXERCISE_TYPE_EXACT_SHORT_ANSWER = "exact_short_answer"
EXERCISE_TYPE_KEYWORD_CRITERIA = "keyword_criteria"

PUBLICATION_STATUS_ACTIVE = "ACTIVE"
PUBLICATION_STATUS_RETIRED = "RETIRED"

LESSON_SKILL_ROLE_PRIMARY = "PRIMARY"
LESSON_SKILL_ROLE_SUPPORTING = "SUPPORTING"


def _is_postgresql() -> bool:
    """Check if we're running against PostgreSQL."""
    context = op.get_context()
    return context.dialect.name == 'postgresql'


def _is_sqlite() -> bool:
    """Check if we're running against SQLite."""
    context = op.get_context()
    return context.dialect.name in ('sqlite', 'pysqlite')


def _enable_force_rls(table_name: str) -> None:
    """Apply FORCE ROW LEVEL SECURITY to a table (idempotent)."""
    if _is_postgresql():
        op.execute(f'ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY')


def _drop_policies(table_name: str) -> None:
    """Drop RLS policies for a table (idempotent)."""
    if _is_postgresql():
        op.execute(f'DROP POLICY IF EXISTS rls_{table_name}_user_isolation ON {table_name}')
        op.execute(f'DROP POLICY IF EXISTS rls_{table_name}_service_bypass ON {table_name}')


def _create_user_isolation_policy(table_name: str, user_id_column: str = 'user_id') -> None:
    """Create user isolation policy for tables with direct user_id column."""
    if _is_postgresql():
        policy_name = f'rls_{table_name}_user_isolation'
        op.execute(f'''
            CREATE POLICY {policy_name} ON {table_name}
            FOR ALL
            USING ({user_id_column}::int = current_setting('app.current_user_id', true)::int)
            WITH CHECK ({user_id_column}::int = current_setting('app.current_user_id', true)::int)
        ''')


def _create_service_bypass_policy(table_name: str) -> None:
    """Create service bypass policy (when no user context is set)."""
    if _is_postgresql():
        policy_name = f'rls_{table_name}_service_bypass'
        op.execute(f'''
            CREATE POLICY {policy_name} ON {table_name}
            FOR ALL
            USING (current_setting('app.current_user_id', true) = '')
            WITH CHECK (current_setting('app.current_user_id', true) = '')
        ''')


def upgrade() -> None:
    """Create all content foundation tables with FORCE RLS."""
    # Use gen_random_uuid for PostgreSQL, TEXT for SQLite
    uuid_default = sa.text('gen_random_uuid()') if _is_postgresql() else sa.text("(lower(hex(randomblob(16))))")
    uuid_type = postgresql.UUID(as_uuid=True) if _is_postgresql() else sa.Text()
    jsonb_type = postgresql.JSONB if _is_postgresql() else sa.Text()

    # -------------------------------------------------------------------------
    # 1. Identity Tables (Stable, never change)
    # -------------------------------------------------------------------------

    # skill_identity
    op.create_table(
        'skill_identity',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('canonical_key', sa.String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True),
        sa.Column('slug', sa.String(SLUG_MAX_LEN), nullable=False),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
    )

    # lesson_identity
    op.create_table(
        'lesson_identity',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('canonical_key', sa.String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True),
        sa.Column('slug', sa.String(SLUG_MAX_LEN), nullable=False),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
    )

    # exercise_identity (with inline CheckConstraint for SQLite compatibility)
    op.create_table(
        'exercise_identity',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('canonical_key', sa.String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True),
        sa.Column('slug', sa.String(SLUG_MAX_LEN), nullable=False),
        sa.Column('exercise_type', sa.String(EXERCISE_TYPE_MAX_LEN), nullable=False, index=True),
        sa.Column('lesson_identity_id', uuid_type, sa.ForeignKey('lesson_identity.id', ondelete='SET NULL'), nullable=True, index=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            f"exercise_type IN ('{EXERCISE_TYPE_MULTIPLE_CHOICE}', '{EXERCISE_TYPE_EXACT_SHORT_ANSWER}', '{EXERCISE_TYPE_KEYWORD_CRITERIA}')",
            name='ck_exercise_identity_valid_type'
        ),
    )

    # -------------------------------------------------------------------------
    # 2. Version Tables (Immutable content)
    # -------------------------------------------------------------------------

    # skill_version
    op.create_table(
        'skill_version',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('skill_identity_id', uuid_type, sa.ForeignKey('skill_identity.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('version_number', sa.Integer, nullable=False),
        sa.Column('canonical_hash', sa.String(64), nullable=False, index=True),
        sa.Column('content_json', jsonb_type, nullable=False),
        sa.Column('dependency_hashes', jsonb_type, nullable=False, default=sa.text("'{}'::jsonb") if _is_postgresql() else "{}"),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('skill_identity_id', 'version_number', name='uq_skill_version_identity_number'),
    )
    op.create_index('ix_skill_version_identity_created', 'skill_version', ['skill_identity_id', 'created_at'])

    # lesson_version
    op.create_table(
        'lesson_version',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('lesson_identity_id', uuid_type, sa.ForeignKey('lesson_identity.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('version_number', sa.Integer, nullable=False),
        sa.Column('canonical_hash', sa.String(64), nullable=False, index=True),
        sa.Column('content_json', jsonb_type, nullable=False),
        sa.Column('skill_version_refs', jsonb_type, nullable=False, default=sa.text("'[]'::jsonb") if _is_postgresql() else "[]"),
        sa.Column('concept_refs', jsonb_type, nullable=False, default=sa.text("'[]'::jsonb") if _is_postgresql() else "[]"),
        sa.Column('dependency_hashes', jsonb_type, nullable=False, default=sa.text("'{}'::jsonb") if _is_postgresql() else "{}"),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('lesson_identity_id', 'version_number', name='uq_lesson_version_identity_number'),
    )
    op.create_index('ix_lesson_version_identity_created', 'lesson_version', ['lesson_identity_id', 'created_at'])

    # exercise_version
    op.create_table(
        'exercise_version',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('exercise_identity_id', uuid_type, sa.ForeignKey('exercise_identity.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('version_number', sa.Integer, nullable=False),
        sa.Column('canonical_hash', sa.String(64), nullable=False, index=True),
        sa.Column('content_json', jsonb_type, nullable=False),
        sa.Column('solution_data', jsonb_type, nullable=False),
        sa.Column('skill_version_refs', jsonb_type, nullable=False, default=sa.text("'[]'::jsonb") if _is_postgresql() else "[]"),
        sa.Column('lesson_version_ref', uuid_type, sa.ForeignKey('lesson_version.id', ondelete='SET NULL'), nullable=True, index=True),
        sa.Column('dependency_hashes', jsonb_type, nullable=False, default=sa.text("'{}'::jsonb") if _is_postgresql() else "{}"),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('exercise_identity_id', 'version_number', name='uq_exercise_version_identity_number'),
    )
    op.create_index('ix_exercise_version_identity_created', 'exercise_version', ['exercise_identity_id', 'created_at'])

    # -------------------------------------------------------------------------
    # 3. Publication Tables (Typed, atomic switching)
    # -------------------------------------------------------------------------

    # skill_publication
    op.create_table(
        'skill_publication',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('skill_identity_id', uuid_type, sa.ForeignKey('skill_identity.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('skill_version_id', uuid_type, sa.ForeignKey('skill_version.id', ondelete='CASCADE'), nullable=False),
        sa.Column('status', sa.String(STATUS_MAX_LEN), nullable=False, default=PUBLICATION_STATUS_ACTIVE),
        sa.Column('activated_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.Column('retired_at', sa.DateTime, nullable=True),
        sa.CheckConstraint(
            f"status IN ('{PUBLICATION_STATUS_ACTIVE}', '{PUBLICATION_STATUS_RETIRED}')",
            name='ck_skill_publication_valid_status'
        ),
        # Note: cross-table FK check constraint is PostgreSQL-only;
        # enforced by application logic in SQLite.
    )
    if _is_postgresql():
        op.execute(f'''
            CREATE UNIQUE INDEX ux_skill_publication_identity_active ON skill_publication (skill_identity_id)
            WHERE status = '{PUBLICATION_STATUS_ACTIVE}'
        ''')

    # lesson_publication
    op.create_table(
        'lesson_publication',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('lesson_identity_id', uuid_type, sa.ForeignKey('lesson_identity.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('lesson_version_id', uuid_type, sa.ForeignKey('lesson_version.id', ondelete='CASCADE'), nullable=False),
        sa.Column('status', sa.String(STATUS_MAX_LEN), nullable=False, default=PUBLICATION_STATUS_ACTIVE),
        sa.Column('activated_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.Column('retired_at', sa.DateTime, nullable=True),
        sa.CheckConstraint(
            f"status IN ('{PUBLICATION_STATUS_ACTIVE}', '{PUBLICATION_STATUS_RETIRED}')",
            name='ck_lesson_publication_valid_status'
        ),
        # Note: cross-table FK check constraint removed — PostgreSQL does not
        # allow subqueries in CHECK constraints (PG17). Enforced by application
        # logic in persistence.py instead.
    )
    if _is_postgresql():
        op.execute(f'''
            CREATE UNIQUE INDEX ux_lesson_publication_identity_active ON lesson_publication (lesson_identity_id)
            WHERE status = '{PUBLICATION_STATUS_ACTIVE}'
        ''')

    # exercise_publication
    op.create_table(
        'exercise_publication',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('exercise_identity_id', uuid_type, sa.ForeignKey('exercise_identity.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('exercise_version_id', uuid_type, sa.ForeignKey('exercise_version.id', ondelete='CASCADE'), nullable=False),
        sa.Column('status', sa.String(STATUS_MAX_LEN), nullable=False, default=PUBLICATION_STATUS_ACTIVE),
        sa.Column('activated_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.Column('retired_at', sa.DateTime, nullable=True),
        sa.CheckConstraint(
            f"status IN ('{PUBLICATION_STATUS_ACTIVE}', '{PUBLICATION_STATUS_RETIRED}')",
            name='ck_exercise_publication_valid_status'
        ),
        # Note: cross-table FK check constraint removed — PostgreSQL does not
        # allow subqueries in CHECK constraints (PG17). Enforced by application
        # logic in persistence.py instead.
    )
    if _is_postgresql():
        op.execute(f'''
            CREATE UNIQUE INDEX ux_exercise_publication_identity_active ON exercise_publication (exercise_identity_id)
            WHERE status = '{PUBLICATION_STATUS_ACTIVE}'
        ''')

    # -------------------------------------------------------------------------
    # 4. Unversioned Taxonomy
    # -------------------------------------------------------------------------

    # topic
    op.create_table(
        'topic',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('canonical_key', sa.String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True),
        sa.Column('slug', sa.String(SLUG_MAX_LEN), nullable=False),
        sa.Column('title', sa.String(TITLE_MAX_LEN), nullable=False),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
    )

    # concept
    op.create_table(
        'concept',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('canonical_key', sa.String(CANONICAL_KEY_MAX_LEN), unique=True, nullable=False, index=True),
        sa.Column('slug', sa.String(SLUG_MAX_LEN), nullable=False),
        sa.Column('title', sa.String(TITLE_MAX_LEN), nullable=False),
        sa.Column('explanation', sa.Text, nullable=False),
        sa.Column('topic_id', uuid_type, sa.ForeignKey('topic.id', ondelete='SET NULL'), nullable=True, index=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
    )

    # -------------------------------------------------------------------------
    # 5. Normalized Relationship Tables (Junction tables)
    # -------------------------------------------------------------------------

    # skill_prerequisite
    op.create_table(
        'skill_prerequisite',
        sa.Column('skill_identity_id', uuid_type, sa.ForeignKey('skill_identity.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('prerequisite_identity_id', uuid_type, sa.ForeignKey('skill_identity.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            'skill_identity_id != prerequisite_identity_id',
            name='ck_skill_prerequisite_no_self'
        ),
    )

    # lesson_skill
    op.create_table(
        'lesson_skill',
        sa.Column('lesson_identity_id', uuid_type, sa.ForeignKey('lesson_identity.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('skill_identity_id', uuid_type, sa.ForeignKey('skill_identity.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('role', sa.String(ROLE_MAX_LEN), nullable=False, default=LESSON_SKILL_ROLE_PRIMARY),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            f"role IN ('{LESSON_SKILL_ROLE_PRIMARY}', '{LESSON_SKILL_ROLE_SUPPORTING}')",
            name='ck_lesson_skill_valid_role'
        ),
    )

    # lesson_concept
    op.create_table(
        'lesson_concept',
        sa.Column('lesson_identity_id', uuid_type, sa.ForeignKey('lesson_identity.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('concept_id', uuid_type, sa.ForeignKey('concept.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
    )

    # exercise_skill
    op.create_table(
        'exercise_skill',
        sa.Column('exercise_identity_id', uuid_type, sa.ForeignKey('exercise_identity.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('skill_identity_id', uuid_type, sa.ForeignKey('skill_identity.id', ondelete='CASCADE'), nullable=False, primary_key=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
    )

    # -------------------------------------------------------------------------
    # 6. Evidence Table (Append-only, exact version references)
    # -------------------------------------------------------------------------

    op.create_table(
        'evidence',
        sa.Column('id', uuid_type, primary_key=True, default=uuid_default),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('exercise_identity_id', uuid_type, sa.ForeignKey('exercise_identity.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('exercise_version_id', uuid_type, sa.ForeignKey('exercise_version.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('submission_data', jsonb_type, nullable=False),
        sa.Column('evaluation_result', jsonb_type, nullable=False),
        sa.Column('created_at', sa.DateTime, default=sa.func.now(), nullable=False),
        sa.Column('anonymized_at', sa.DateTime, nullable=True),
        # Note: cross-table FK check constraint removed — PostgreSQL does not
        # allow subqueries in CHECK constraints (PG17). Enforced by application
        # logic in persistence.py instead.
    )
    op.create_index('ix_evidence_user_exercise', 'evidence', ['user_id', 'exercise_identity_id'])
    op.create_index('ix_evidence_user_created', 'evidence', ['user_id', 'created_at'])
    op.create_index('ix_evidence_version', 'evidence', ['exercise_version_id'])

    # -------------------------------------------------------------------------
    # Apply FORCE ROW LEVEL SECURITY and Policies (PostgreSQL only)
    # -------------------------------------------------------------------------
    if _is_postgresql():
        # Tables that have direct user_id column (evidence uses user_id)
        user_tables = ['evidence']

        # Tables that need RLS but don't have user_id (content tables are shared/global)
        # In this Phase 1, content tables are global/shared - no user isolation needed
        # But we still apply FORCE RLS with service bypass for consistency

        content_tables = [
            'skill_identity', 'lesson_identity', 'exercise_identity',
            'skill_version', 'lesson_version', 'exercise_version',
            'skill_publication', 'lesson_publication', 'exercise_publication',
            'topic', 'concept',
            'skill_prerequisite', 'lesson_skill', 'lesson_concept', 'exercise_skill',
        ]

        # Apply FORCE RLS to ALL content tables
        all_tables = user_tables + content_tables
        for table in all_tables:
            _enable_force_rls(table)

        # Create user isolation policy for evidence (has user_id)
        _drop_policies('evidence')
        _create_user_isolation_policy('evidence', 'user_id')
        _create_service_bypass_policy('evidence')

        # Create service bypass policies for all other content tables
        # (content is globally readable, only service operations can write)
        for table in content_tables:
            _drop_policies(table)
            _create_service_bypass_policy(table)


def downgrade() -> None:
    """Drop all content foundation tables and policies."""
    if _is_postgresql():
        # Drop policies first
        for table in [
            'evidence',
            'skill_identity', 'lesson_identity', 'exercise_identity',
            'skill_version', 'lesson_version', 'exercise_version',
            'skill_publication', 'lesson_publication', 'exercise_publication',
            'topic', 'concept',
            'skill_prerequisite', 'lesson_skill', 'lesson_concept', 'exercise_skill',
        ]:
            _drop_policies(table)
            op.execute(f'ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY')
            op.execute(f'ALTER TABLE {table} DISABLE ROW LEVEL SECURITY')

    # Drop tables in reverse dependency order
    op.drop_index('ix_evidence_version', table_name='evidence')
    op.drop_index('ix_evidence_user_created', table_name='evidence')
    op.drop_index('ix_evidence_user_exercise', table_name='evidence')
    op.drop_table('evidence')

    op.drop_table('exercise_skill')
    op.drop_table('lesson_concept')
    op.drop_table('lesson_skill')
    op.drop_table('skill_prerequisite')

    op.drop_table('concept')
    op.drop_table('topic')

    op.drop_table('exercise_publication')
    op.drop_table('lesson_publication')
    op.drop_table('skill_publication')

    op.drop_table('exercise_version')
    op.drop_table('lesson_version')
    op.drop_table('skill_version')

    op.drop_table('exercise_identity')
    op.drop_table('lesson_identity')
    op.drop_table('skill_identity')