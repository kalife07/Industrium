"""Maps of a property

Revision: 0008
Previous: 0007
"""

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"

BEFORE = (
    "TITLE_DEED",
    "PROPERTY_PHOTO",
    "ID_CARD",
    "PASSPORT",
    "LEASE_CONTRACT",
    "SIGNED_LEASE",
    "RECEIPT",
    "INVOICE",
    "TICKET_PHOTO",
    "OTHER",
)
OF_A_PROPERTY = ("TITLE_DEED", "PROPERTY_PHOTO")
ADDED = ("PROPERTY_MAP",)


def upgrade() -> None:
    _allow(BEFORE + ADDED, OF_A_PROPERTY + ADDED)


def downgrade() -> None:
    """Refused by the database while there is a map."""
    _allow(BEFORE, OF_A_PROPERTY)


def _allow(types: tuple[str, ...], of_a_property: tuple[str, ...]) -> None:
    op.execute(
        f"""
        ALTER TABLE app.documents
          DROP CONSTRAINT documents_type_check,
          DROP CONSTRAINT documents_parent_matches_type,
          ADD CONSTRAINT documents_type_check CHECK (type IN ({_listed(types)})),
          ADD CONSTRAINT documents_parent_matches_type CHECK (CASE
            WHEN type IN ({_listed(of_a_property)}) THEN property_id IS NOT NULL
            WHEN type IN ('ID_CARD','PASSPORT') THEN tenant_id IS NOT NULL
            WHEN type = 'LEASE_CONTRACT' THEN lease_id IS NOT NULL
            WHEN type = 'RECEIPT' THEN payment_id IS NOT NULL
            WHEN type = 'TICKET_PHOTO' THEN ticket_id IS NOT NULL
            WHEN type = 'SIGNED_LEASE'
              THEN num_nonnulls(property_id, tenant_id, payment_id, expense_id, ticket_id) = 0
            WHEN type = 'INVOICE'
              THEN num_nonnulls(property_id, tenant_id, lease_id, payment_id, ticket_id) = 0
            ELSE true END)
        """
    )


def _listed(names: tuple[str, ...]) -> str:
    return ", ".join(f"'{name}'" for name in names)
