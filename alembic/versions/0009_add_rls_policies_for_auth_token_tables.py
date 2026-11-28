"""add_rls_policies_for_auth_token_tables

Revision ID: 0009_add_rls_policies_for_auth_token_tables
Revises: 0008_auth_token_tables
Create Date: 2026-11-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0009_auth_token_rls'
down_revision: Union[str, Sequence[str], None] = '0008_auth_token_tables'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add RLS policies for verification_tokens and password_reset_tokens."""
    conn = op.get_bind()

    # Enable RLS on the new tables
    for table in ('verification_tokens', 'password_reset_tokens'):
        conn.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        conn.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))

    # Create service-bypass policy (for unauthenticated service operations)
    for table in ('verification_tokens', 'password_reset_tokens'):
        safe_tbl = f'"{table}"'
        safe_pol = f'rls_{table}_service_bypass'
        conn.execute(sa.text(f"""
            CREATE POLICY {safe_pol} ON {safe_tbl}
            FOR ALL
            USING (current_setting('app.current_user_id'::text, true) = ''::text AND guriq_security.can_service_bypass())
            WITH CHECK (current_setting('app.current_user_id'::text, true) = ''::text AND guriq_security.can_service_bypass())
        """))

    # Create user-isolation policy (for authenticated user operations on their own tokens)
    for table in ('verification_tokens', 'password_reset_tokens'):
        safe_tbl = f'"{table}"'
        safe_pol = f'rls_{table}_user_isolation'
        conn.execute(sa.text(f"""
            CREATE POLICY {safe_pol} ON {safe_tbl}
            FOR ALL
            USING (user_id = (NULLIF(current_setting('app.current_user_id'::text, true), ''::text))::integer)
            WITH CHECK (user_id = (NULLIF(current_setting('app.current_user_id'::text, true), ''::text))::integer)
        """))

    # Grant CRUD to guriq_app on these user-scoped tables
    for table in ('verification_tokens', 'password_reset_tokens'):
        conn.execute(sa.text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{table}" TO guriq_app'))

    # Grant ALL to guriq_migration
    for table in ('verification_tokens', 'password_reset_tokens'):
        conn.execute(sa.text(f'GRANT ALL PRIVILEGES ON "{table}" TO guriq_migration'))


def downgrade() -> None:
    """Downgrade - drop policies and grants."""
    conn = op.get_bind()

    # Revoke grants
    for table in ('verification_tokens', 'password_reset_tokens'):
        conn.execute(sa.text(f'REVOKE ALL PRIVILEGES ON "{table}" FROM guriq_app'))
        conn.execute(sa.text(f'REVOKE ALL PRIVILEGES ON "{table}" FROM guriq_migration'))

    # Drop policies
    for table in ('verification_tokens', 'password_reset_tokens'):
        conn.execute(sa.text(f'DROP POLICY IF EXISTS rls_{table}_service_bypass ON "{table}"'))
        conn.execute(sa.text(f'DROP POLICY IF EXISTS rls_{table}_user_isolation ON "{table}"'))

    # Disable RLS
    for table in ('verification_tokens', 'password_reset_tokens'):
        conn.execute(sa.text(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY'))
        conn.execute(sa.text(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'))
