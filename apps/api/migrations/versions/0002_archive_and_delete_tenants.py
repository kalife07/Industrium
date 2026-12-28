"""Tenants can be archived, and deleted when nothing refers to them

Revision: 0002
Previous: 0001
"""

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"

LINK = "tenant_invitations_organization_id_tenant_id_fkey"


def upgrade() -> None:
    op.execute("ALTER TABLE app.tenants ADD COLUMN archived_at timestamptz")
    # Row-level security already limits this to the landlord's own tenants. The links from leases,
    # payments and documents still refuse it.
    op.execute("GRANT DELETE ON app.tenants TO app_api")
    # An invitation is worth nothing without its tenant.
    _link_invitations("ON DELETE CASCADE")


def downgrade() -> None:
    _link_invitations("")
    op.execute("REVOKE DELETE ON app.tenants FROM app_api")
    op.execute("ALTER TABLE app.tenants DROP COLUMN archived_at")


def _link_invitations(on_delete: str) -> None:
    op.execute(f"ALTER TABLE app.tenant_invitations DROP CONSTRAINT {LINK}")
    op.execute(
        f"ALTER TABLE app.tenant_invitations ADD CONSTRAINT {LINK}"
        " FOREIGN KEY (organization_id, tenant_id)"
        f" REFERENCES app.tenants (organization_id, id) {on_delete}"
    )
