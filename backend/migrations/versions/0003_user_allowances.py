"""Add a per-user execution allowance."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("monthly_execution_limit", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("users", "monthly_execution_limit")
