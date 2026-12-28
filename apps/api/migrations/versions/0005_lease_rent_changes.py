"""Rent changes agreed while a lease is active

Revision: 0005
Previous: 0004
"""

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"

OWN = (
    "(SELECT app.ctx_role()) = 'LANDLORD' AND organization_id = (SELECT app.ctx_organization_id())"
)
OF_AN_ACTIVE_LEASE = "lease_id IN (SELECT id FROM app.leases WHERE status = 'ACTIVE')"

STATEMENTS = (
    """
    CREATE TABLE app.lease_rent_changes (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      organization_id uuid NOT NULL REFERENCES app.organizations (id),
      lease_id uuid NOT NULL,
      sequence smallint NOT NULL CHECK (sequence > 0),
      start_date date NOT NULL,
      end_date date NOT NULL,
      amount numeric(18,2) NOT NULL CHECK (amount > 0),
      agreed_on date NOT NULL,
      note text,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (lease_id, sequence),
      FOREIGN KEY (organization_id, lease_id) REFERENCES app.leases (organization_id, id),
      CONSTRAINT lease_rent_changes_dates_in_order CHECK (end_date >= start_date)
    )
    """,
    "CREATE TRIGGER set_updated_at BEFORE UPDATE ON app.lease_rent_changes"
    " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()",
    "ALTER TABLE app.lease_rent_changes ENABLE ROW LEVEL SECURITY",
    # A record of what was agreed: added, never changed or removed.
    "GRANT SELECT, INSERT ON app.lease_rent_changes TO app_api",
    "CREATE POLICY lease_rent_changes_landlord_select ON app.lease_rent_changes"
    f" FOR SELECT TO app_api USING ({OWN})",
    "CREATE POLICY lease_rent_changes_landlord_insert ON app.lease_rent_changes"
    f" FOR INSERT TO app_api WITH CHECK ({OWN} AND {OF_AN_ACTIVE_LEASE})",
    "CREATE POLICY lease_rent_changes_portal_select ON app.lease_rent_changes"
    " FOR SELECT TO app_api USING ((SELECT app.ctx_role()) = 'TENANT'"
    " AND lease_id IN (SELECT id FROM app.leases))",
    # A replaced charge is voided first, so a period is never owed twice.
    "CREATE UNIQUE INDEX rent_charges_one_per_period ON app.rent_charges (lease_id, period_start)"
    " WHERE voided_at IS NULL",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP INDEX app.rent_charges_one_per_period")
    op.execute("DROP TABLE app.lease_rent_changes")
