"""Utilities: water, electricity, tax and maintenance amounts of each property

Revision: 0009
Previous: 0008
"""

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"

BILLS = ("water", "electricity", "tax", "maintenance")
PARTS = ("amount", "currency")
OWN = (
    "(SELECT app.ctx_role()) = 'LANDLORD' AND organization_id = (SELECT app.ctx_organization_id())"
)


def _columns(bill: str) -> str:
    return f"""
      {bill}_amount numeric(18,2) CHECK ({bill}_amount > 0),
      {bill}_currency text CHECK ({bill}_currency IN ('USD','LBP')),
      CONSTRAINT utility_accounts_{bill}_complete
        CHECK (num_nonnulls({bill}_amount, {bill}_currency) IN (0, 2)),
      CONSTRAINT utility_accounts_{bill}_lbp_whole
        CHECK ({bill}_currency <> 'LBP' OR {bill}_amount = trunc({bill}_amount)),"""


CHANGEABLE = ", ".join(["name", *(f"{bill}_{part}" for bill in BILLS for part in PARTS)])

STATEMENTS = (
    f"""
    CREATE TABLE app.utility_accounts (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      organization_id uuid NOT NULL REFERENCES app.organizations (id),
      property_id uuid UNIQUE,
      name text,{"".join(_columns(bill) for bill in BILLS)}
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      FOREIGN KEY (organization_id, property_id)
        REFERENCES app.properties (organization_id, id) ON DELETE CASCADE,
      CONSTRAINT utility_accounts_property_or_name CHECK (num_nonnulls(property_id, name) = 1)
    )
    """,
    "CREATE INDEX utility_accounts_organization_idx ON app.utility_accounts (organization_id)",
    "CREATE TRIGGER set_updated_at BEFORE UPDATE ON app.utility_accounts"
    " FOR EACH ROW EXECUTE FUNCTION app.set_updated_at()",
    "ALTER TABLE app.utility_accounts ENABLE ROW LEVEL SECURITY",
    "GRANT SELECT, INSERT, DELETE ON app.utility_accounts TO app_api",
    f"GRANT UPDATE ({CHANGEABLE}) ON app.utility_accounts TO app_api",
    "CREATE POLICY utility_accounts_landlord_select ON app.utility_accounts"
    f" FOR SELECT TO app_api USING ({OWN})",
    "CREATE POLICY utility_accounts_landlord_insert ON app.utility_accounts"
    f" FOR INSERT TO app_api WITH CHECK ({OWN})",
    "CREATE POLICY utility_accounts_landlord_update ON app.utility_accounts"
    f" FOR UPDATE TO app_api USING ({OWN}) WITH CHECK ({OWN})",
    # That of a property goes only with its property.
    "CREATE POLICY utility_accounts_landlord_delete ON app.utility_accounts"
    f" FOR DELETE TO app_api USING ({OWN} AND property_id IS NULL)",
    # In the database, so that no way of adding a property can forget it.
    """
    CREATE FUNCTION app.add_utility_account() RETURNS trigger LANGUAGE plpgsql
    SET search_path = '' AS $$
    BEGIN
      INSERT INTO app.utility_accounts (organization_id, property_id, created_at)
      VALUES (NEW.organization_id, NEW.id, NEW.created_at);
      RETURN NULL;
    END $$
    """,
    "REVOKE ALL ON FUNCTION app.add_utility_account() FROM PUBLIC",
    "CREATE TRIGGER add_utility_account AFTER INSERT ON app.properties"
    " FOR EACH ROW EXECUTE FUNCTION app.add_utility_account()",
    "INSERT INTO app.utility_accounts (organization_id, property_id, created_at)"
    " SELECT organization_id, id, created_at FROM app.properties",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TRIGGER add_utility_account ON app.properties")
    op.execute("DROP FUNCTION app.add_utility_account()")
    op.execute("DROP TABLE app.utility_accounts")
