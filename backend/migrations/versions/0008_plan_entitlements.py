"""Enforce plan features independently of catalog copy."""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("billing_plan_versions", sa.Column("policies", sa.JSON(), server_default="{}", nullable=False))
    plans = sa.table("billing_plans", sa.column("id", sa.String()), sa.column("slug", sa.String()))
    versions = sa.table("billing_plan_versions", sa.column("plan_id", sa.String()), sa.column("policies", sa.JSON()))
    for slug in ("professional", "agency", "enterprise"):
        op.execute(versions.update().where(versions.c.plan_id.in_(sa.select(plans.c.id).where(plans.c.slug == slug))).values(
            policies={"monitoring": True, "branded_reports": slug in {"agency", "enterprise"}}))


def downgrade():
    op.drop_column("billing_plan_versions", "policies")
