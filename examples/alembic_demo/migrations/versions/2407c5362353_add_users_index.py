"""add users index

Revision ID: 2407c5362353
Revises: 
Create Date: 2026-12-05 01:01:47.161015

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2407c5362353'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("idx_users_email", "users", ["email"])
    op.alter_column("users", "email", nullable=False)


def downgrade() -> None:
    op.drop_index("idx_users_email", table_name="users")
    op.alter_column("users", "email", nullable=True)