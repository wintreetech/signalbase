"""Track rate bucket expiration for periodic cleanup."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("rate_buckets", sa.Column("expires_at", sa.DateTime(), nullable=True))
    op.create_index("ix_rate_buckets_expires_at", "rate_buckets", ["expires_at"])


def downgrade():
    op.drop_index("ix_rate_buckets_expires_at", table_name="rate_buckets")
    op.drop_column("rate_buckets", "expires_at")
