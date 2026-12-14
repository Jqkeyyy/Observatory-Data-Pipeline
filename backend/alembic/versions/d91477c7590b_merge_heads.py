"""merge heads

Revision ID: d91477c7590b
Revises: d5d9fa1c2a70
Create Date: 2026-12-11 19:50:10.013286

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd91477c7590b'
down_revision: Union[str, Sequence[str], None] = 'd5d9fa1c2a70'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
