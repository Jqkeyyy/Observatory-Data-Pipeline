"""Add the student contributor role.

Revision ID: f42b8b2c3f91
Revises: d91477c7590b
Create Date: 2026-12-11 21:22:00
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f42b8b2c3f91"
down_revision: Union[str, Sequence[str], None] = "d91477c7590b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('admin', 'student', 'user')",
    )


def downgrade() -> None:
    op.execute("UPDATE users SET role = 'user' WHERE role = 'student'")
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.create_check_constraint("ck_users_role", "users", "role IN ('admin', 'user')")
