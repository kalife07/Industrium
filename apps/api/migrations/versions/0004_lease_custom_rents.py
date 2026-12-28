"""Another rent for some of a lease's payment periods

Revision: 0004
Previous: 0003
"""

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"

OWN = (
    "(SELECT app.ctx_role()) = 'LANDLORD' AND organization_id = (SELECT app.ctx_organization_id())"
)
OF_A_DRAFT = "lease_id IN (SELECT id FROM app.leases WHERE status = 'DRAFT')"

STATEMENTS = (
    """
    CREATE TABLE app.lease_custom_rents (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      organization_id uuid NOT NULL REFERENCES app.organizations (id),
      lease_id uuid NOT NULL,
      start_date date NOT NULL,
      end_date date NOT NULL,
      amount numeric(18,2) NOT NULL CHECK (amount > 0),
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      FOREIGN KEY (organization_id, lease_id) REFERENCES app.leases (organization_id, id),
      CONSTRAINT lease_custom_rents_dates_in_order CHECK (end_date >= start_date),
      CONSTRAINT lease_custom_rents_no_overlap EXCLUDE USING gist (
        lease_id WITH =, daterange(start_date, end_date, '[]') WITH &&
      )
    )
    """,
    "CREATE TRIGGER set_updated_at BEFORE UPDATE ON app.lease_custom_rents"
    " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()",
    "ALTER TABLE app.lease_custom_rents ENABLE ROW LEVEL SECURITY",
    # Once a lease is active its terms are fixed, so these rows can't be added or removed any more.
    "GRANT SELECT, INSERT, DELETE ON app.lease_custom_rents TO app_api",
    "CREATE POLICY lease_custom_rents_landlord_select ON app.lease_custom_rents"
    f" FOR SELECT TO app_api USING ({OWN})",
    "CREATE POLICY lease_custom_rents_landlord_insert ON app.lease_custom_rents"
    f" FOR INSERT TO app_api WITH CHECK ({OWN} AND {OF_A_DRAFT})",
    "CREATE POLICY lease_custom_rents_landlord_delete ON app.lease_custom_rents"
    f" FOR DELETE TO app_api USING ({OWN} AND {OF_A_DRAFT})",
    "CREATE POLICY lease_custom_rents_portal_select ON app.lease_custom_rents"
    " FOR SELECT TO app_api USING ((SELECT app.ctx_role()) = 'TENANT'"
    " AND lease_id IN (SELECT id FROM app.leases))",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TABLE app.lease_custom_rents")
