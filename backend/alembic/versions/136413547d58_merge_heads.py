"""merge heads

Revision ID: 136413547d58
Revises: 70946c592380, f42b8b2c3f91
Create Date: 2026-12-11 21:35:39.097871

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '136413547d58'
down_revision: Union[str, Sequence[str], None] = ('70946c592380', 'f42b8b2c3f91')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
