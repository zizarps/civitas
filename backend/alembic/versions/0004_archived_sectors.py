"""archived sectors

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sectors", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.alter_column("sectors", "is_active", server_default=None)


def downgrade() -> None:
    op.drop_column("sectors", "is_active")
