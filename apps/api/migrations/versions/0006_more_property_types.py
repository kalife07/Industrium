"""More property types

Revision: 0006
Previous: 0005
"""

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"

BEFORE = ("APARTMENT", "CHALET", "OFFICE", "RETAIL")
ADDED = (
    "AGRICULTURE",
    "INDUSTRIAL",
    "RECREATIONAL",
    "SPORT",
    "RESTAURANT",
    "SHOWROOM",
    "WAREHOUSE",
    "CAR_DEALER",
    "CAR_SERVICE",
    "DRIVING_SCHOOL",
    "VACANT",
    "NOT_FOR_RENT",
)


def upgrade() -> None:
    _allow(BEFORE + ADDED)


def downgrade() -> None:
    """Refused by the database while a property has one of the added types."""
    _allow(BEFORE)


def _allow(types: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{name}'" for name in types)
    op.execute(
        "ALTER TABLE app.properties DROP CONSTRAINT properties_type_check,"
        f" ADD CONSTRAINT properties_type_check CHECK (type IN ({listed}))"
    )
