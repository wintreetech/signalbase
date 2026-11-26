"""Store project access selected when issuing invitations."""

import sqlalchemy as sa
from alembic import op


revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("invitations", sa.Column("project_ids", sa.JSON(), nullable=False, server_default="[]"))


def downgrade():
    op.drop_column("invitations", "project_ids")
