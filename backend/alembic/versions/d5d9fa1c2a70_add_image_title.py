"""add image title

Revision ID: d5d9fa1c2a70
Revises: b3f9c2d71e40
Create Date: 2026-12-11 19:39:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d5d9fa1c2a70"
down_revision: Union[str, Sequence[str], None] = "b3f9c2d71e40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("image", sa.Column("title", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("image", "title")
