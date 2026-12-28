"""Initial schema, row-level security and database functions

Revision: 0001
Previous: none
"""

from pathlib import Path

from alembic import op

revision: str = "0001"
down_revision: str | None = None


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text()
    # asyncpg runs one statement at a time through SQLAlchemy, so the script goes straight to it.
    # It still runs inside Alembic's transaction.
    connection = op.get_bind().connection.dbapi_connection
    if connection is None:
        raise RuntimeError("No database connection")
    connection.run_async(lambda driver: driver.execute(sql))


def downgrade() -> None:
    # The app_api role stays: it belongs to the server, not to this database.
    op.execute("DROP SCHEMA app CASCADE")
