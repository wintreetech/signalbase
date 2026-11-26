"""Initialize the shared budget coordination row."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    table = sa.table("application_settings", sa.column("key", sa.String), sa.column("value", sa.JSON))
    op.bulk_insert(table, [{"key": "budget_lock", "value": {"locked": True}}])


def downgrade():
    op.execute("DELETE FROM application_settings WHERE key = 'budget_lock'")
