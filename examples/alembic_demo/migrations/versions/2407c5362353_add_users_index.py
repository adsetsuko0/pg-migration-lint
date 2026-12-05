"""add users index

Revision ID: 2407c5362353
Revises: 
Create Date: 2026-12-05 01:01:47.161015

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '2407c5362353'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("idx_users_email", "users", ["email"])
    op.alter_column("users", "email", nullable=False)


def downgrade() -> None:
    op.drop_index("idx_users_email", table_name="users")
    op.alter_column("users", "email", nullable=True)