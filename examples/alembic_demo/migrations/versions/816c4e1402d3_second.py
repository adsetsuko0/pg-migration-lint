"""second

Revision ID: 816c4e1402d3
Revises: 2407c5362353
Create Date: 2026-12-05 12:40:01.881361

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '816c4e1402d3'
down_revision: Union[str, Sequence[str], None] = '2407c5362353'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("idx_x", "users", ["name"])


def downgrade() -> None:
    """Downgrade schema."""
    pass
