"""allow_scoped_auth_rls_lookup

Revision ID: 7f4c9a21e80b
Revises: 3ec2c99437e9
Create Date: 2026-12-25 11:18:00.000000
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "7f4c9a21e80b"
down_revision: str | None = "3ec2c99437e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            """
            CREATE POLICY auth_lookup_org_memberships ON org_memberships
                FOR SELECT
                USING (current_setting('app.auth_lookup', true) = 'on');
            """
        )
        op.execute(
            """
            CREATE POLICY auth_lookup_refresh_tokens ON refresh_tokens
                FOR SELECT
                USING (current_setting('app.auth_lookup', true) = 'on');
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS auth_lookup_refresh_tokens ON refresh_tokens;")
        op.execute("DROP POLICY IF EXISTS auth_lookup_org_memberships ON org_memberships;")
