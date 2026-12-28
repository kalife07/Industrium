"""Remember which leases were ended by their renewal, so cancelling it can reopen them

Revision: 0003
Previous: 0002
"""

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE app.leases ADD COLUMN ended_by_renewal boolean NOT NULL DEFAULT false,"
        " ADD CONSTRAINT leases_ended_by_renewal CHECK (NOT ended_by_renewal OR status = 'ENDED')"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE app.leases DROP COLUMN ended_by_renewal")
