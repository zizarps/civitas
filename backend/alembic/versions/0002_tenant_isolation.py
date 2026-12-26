"""spatial indexes, row-level security and least-privilege grants

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

APP_ROLE = "civitas_app"

TENANT_TABLES = (
    "assignments",
    "audit_logs",
    "incident_attachments",
    "incident_categories",
    "incident_counters",
    "incident_events",
    "incidents",
    "notifications",
    "points_of_interest",
    "resource_logs",
    "resources",
    "sectors",
    "shifts",
    "staff_members",
)
APPEND_ONLY = ("audit_logs", "incident_events", "resource_logs")
SPATIAL = (
    ("incidents", "location"),
    ("points_of_interest", "location"),
    ("resources", "location"),
    ("sectors", "geom"),
)


def upgrade() -> None:
    for table, column in SPATIAL:
        op.execute(f"CREATE INDEX gix_{table}_{column} ON {table} USING gist ({column})")
    # Distances in metres use geography, which needs its own index.
    op.execute("CREATE INDEX gix_resources_geography ON resources USING gist ((location::geography))")

    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON organizations, users, user_sessions TO {APP_ROLE}"
    )
    # Roles are code: only a deployment changes them.
    op.execute(f"GRANT SELECT ON roles TO {APP_ROLE}")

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
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON {table} FROM {APP_ROLE}")
    op.execute(f"REVOKE ALL ON organizations, users, user_sessions, roles FROM {APP_ROLE}")
    op.execute("DROP INDEX gix_resources_geography")
    for table, column in SPATIAL:
        op.execute(f"DROP INDEX gix_{table}_{column}")
