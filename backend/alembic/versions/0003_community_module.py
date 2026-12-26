"""community module

Revision ID: 0003
Revises: 0002
"""

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

APP_ROLE = "civitas_app"
TENANT_TABLES = (
    "community_commitments",
    "community_meetings",
    "community_organizations",
    "community_request_counters",
    "community_request_events",
    "community_requests",
    "departments",
)
APPEND_ONLY = ("community_request_events",)


def upgrade() -> None:
    op.create_table('community_request_counters',
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('year', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('last', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], name=op.f('fk_community_request_counters_organization_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('organization_id', 'year', name=op.f('pk_community_request_counters'))
    )
    op.create_table('departments',
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], name=op.f('fk_departments_organization_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_departments')),
    sa.UniqueConstraint('organization_id', 'name', name=op.f('uq_departments_organization_id_name'))
    )
    op.create_table('community_organizations',
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('sector_id', sa.Uuid(), nullable=True),
    sa.Column('contact', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], name=op.f('fk_community_organizations_organization_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['sector_id'], ['sectors.id'], name=op.f('fk_community_organizations_sector_id'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_community_organizations')),
    sa.UniqueConstraint('organization_id', 'name', name=op.f('uq_community_organizations_organization_id_name'))
    )
    op.create_table('community_meetings',
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('place', sa.Text(), nullable=False),
    sa.Column('sector_id', sa.Uuid(), nullable=True),
    sa.Column('community_organization_id', sa.Uuid(), nullable=True),
    sa.Column('attendance', sa.Integer(), nullable=True),
    sa.Column('minutes', sa.Text(), nullable=True),
    sa.Column('is_cancelled', sa.Boolean(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['community_organization_id'], ['community_organizations.id'], name=op.f('fk_community_meetings_community_organization_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], name=op.f('fk_community_meetings_organization_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['sector_id'], ['sectors.id'], name=op.f('fk_community_meetings_sector_id'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_community_meetings'))
    )
    op.create_index(op.f('ix_community_meetings_organization_id_starts_at'), 'community_meetings', ['organization_id', 'starts_at'], unique=False)
    op.create_table('community_requests',
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('topic', sa.Text(), nullable=True),
    sa.Column('subject', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('contact', sa.Text(), nullable=True),
    sa.Column('sector_id', sa.Uuid(), nullable=True),
    sa.Column('community_organization_id', sa.Uuid(), nullable=True),
    sa.Column('department_id', sa.Uuid(), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('resolution', sa.Text(), nullable=True),
    sa.Column('satisfaction', sa.Integer(), nullable=True),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.CheckConstraint("(kind = 'infrastructure') = (topic IS NOT NULL)", name=op.f('ck_community_requests_topic_by_kind')),
    sa.CheckConstraint('satisfaction BETWEEN 1 AND 5', name=op.f('ck_community_requests_satisfaction_range')),
    sa.ForeignKeyConstraint(['community_organization_id'], ['community_organizations.id'], name=op.f('fk_community_requests_community_organization_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name=op.f('fk_community_requests_department_id')),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], name=op.f('fk_community_requests_organization_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['sector_id'], ['sectors.id'], name=op.f('fk_community_requests_sector_id'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_community_requests')),
    sa.UniqueConstraint('organization_id', 'code', name=op.f('uq_community_requests_organization_id_code'))
    )
    op.create_index(op.f('ix_community_requests_organization_id_created_at'), 'community_requests', ['organization_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_community_requests_organization_id_status'), 'community_requests', ['organization_id', 'status'], unique=False)
    op.create_table('community_commitments',
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('due_on', sa.Date(), nullable=False),
    sa.Column('department_id', sa.Uuid(), nullable=False),
    sa.Column('meeting_id', sa.Uuid(), nullable=True),
    sa.Column('request_id', sa.Uuid(), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('completion_note', sa.Text(), nullable=True),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name=op.f('fk_community_commitments_department_id')),
    sa.ForeignKeyConstraint(['meeting_id'], ['community_meetings.id'], name=op.f('fk_community_commitments_meeting_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], name=op.f('fk_community_commitments_organization_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['request_id'], ['community_requests.id'], name=op.f('fk_community_commitments_request_id'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_community_commitments'))
    )
    op.create_index(op.f('ix_community_commitments_meeting_id'), 'community_commitments', ['meeting_id'], unique=False)
    op.create_index(op.f('ix_community_commitments_organization_id_due_on'), 'community_commitments', ['organization_id', 'due_on'], unique=False)
    op.create_index(op.f('ix_community_commitments_request_id'), 'community_commitments', ['request_id'], unique=False)
    op.create_table('community_request_events',
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('actor_name', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('message', sa.Text(), nullable=True),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('organization_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], name=op.f('fk_community_request_events_organization_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['request_id'], ['community_requests.id'], name=op.f('fk_community_request_events_request_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_community_request_events'))
    )
    op.create_index(op.f('ix_community_request_events_request_id_created_at'), 'community_request_events', ['request_id', 'created_at'], unique=False)

    for table in TENANT_TABLES:
        grants = "SELECT, INSERT" if table in APPEND_ONLY else "SELECT, INSERT, UPDATE, DELETE"
        op.execute(f"GRANT {grants} ON {table} TO {APP_ROLE}")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (organization_id = nullif(current_setting('app.org_id', true), '')::uuid) "
            "WITH CHECK (organization_id = nullif(current_setting('app.org_id', true), '')::uuid)"
        )


def downgrade() -> None:
    op.drop_index(op.f('ix_community_request_events_request_id_created_at'), table_name='community_request_events')
    op.drop_table('community_request_events')
    op.drop_index(op.f('ix_community_commitments_request_id'), table_name='community_commitments')
    op.drop_index(op.f('ix_community_commitments_organization_id_due_on'), table_name='community_commitments')
    op.drop_index(op.f('ix_community_commitments_meeting_id'), table_name='community_commitments')
    op.drop_table('community_commitments')
    op.drop_index(op.f('ix_community_requests_organization_id_status'), table_name='community_requests')
    op.drop_index(op.f('ix_community_requests_organization_id_created_at'), table_name='community_requests')
    op.drop_table('community_requests')
    op.drop_index(op.f('ix_community_meetings_organization_id_starts_at'), table_name='community_meetings')
    op.drop_table('community_meetings')
    op.drop_table('community_organizations')
    op.drop_table('departments')
    op.drop_table('community_request_counters')
