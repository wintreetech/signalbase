"""Track approved visitor visibility samples separately from website audits."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("public_checks") as batch:
        batch.add_column(sa.Column("brand", sa.String(120), nullable=True))
        batch.add_column(sa.Column("visibility_requested", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("visibility_job_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_public_checks_job", "analysis_jobs", ["visibility_job_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_public_checks_visibility_job_id", ["visibility_job_id"])


def downgrade():
    with op.batch_alter_table("public_checks") as batch:
        batch.drop_index("ix_public_checks_visibility_job_id")
        batch.drop_constraint("fk_public_checks_job", type_="foreignkey")
        batch.drop_column("visibility_job_id")
        batch.drop_column("visibility_requested")
        batch.drop_column("brand")
