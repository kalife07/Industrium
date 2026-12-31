"""The landlord's private notes on a lease

Revision: 0007
Previous: 0006
"""

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"


def upgrade() -> None:
    op.execute("ALTER TABLE app.leases ADD COLUMN notes text")


def downgrade() -> None:
    op.execute("ALTER TABLE app.leases DROP COLUMN notes")
