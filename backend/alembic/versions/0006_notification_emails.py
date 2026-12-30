"""emails for notifications

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "notifications", sa.Column("email_due_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "notifications",
        sa.Column("email_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.alter_column("notifications", "email_attempts", server_default=None)
    op.add_column(
        "notifications", sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_notifications_email_due_at",
        "notifications",
        ["email_due_at"],
        postgresql_where=sa.text("email_due_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_email_due_at", "notifications")
    op.drop_column("notifications", "emailed_at")
    op.drop_column("notifications", "email_attempts")
    op.drop_column("notifications", "email_due_at")
