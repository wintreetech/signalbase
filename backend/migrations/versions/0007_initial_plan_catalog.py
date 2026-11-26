"""Seed configurable public plan proposals."""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

CATALOG = [
    ("starter", "Starter", 2900, 500, 1, 10, ["Visibility and citations", "Competitor analysis", "Standard reports"]),
    ("professional", "Professional", 6900, 2000, 5, 50, ["Everything in Starter", "Automated monitoring", "GEO recommendations"]),
    ("agency", "Agency", 14900, 5000, 15, 100, ["Everything in Professional", "Team collaboration", "Branded reports"]),
    ("enterprise", "Enterprise", 29900, 12000, 50, 200, ["Everything in Agency", "Flexible workspace allowances", "Advanced administration"]),
]


def upgrade():
    from datetime import datetime, timezone
    plans = sa.table("billing_plans", sa.column("id", sa.String()), sa.column("created_at", sa.DateTime()),
                     sa.column("updated_at", sa.DateTime()), sa.column("slug", sa.String()), sa.column("enabled", sa.Boolean()),
                     sa.column("current_version", sa.Integer()))
    versions = sa.table("billing_plan_versions", sa.column("id", sa.String()), sa.column("created_at", sa.DateTime()),
                        sa.column("updated_at", sa.DateTime()), sa.column("plan_id", sa.String()), sa.column("version", sa.Integer()),
                        sa.column("name", sa.String()), sa.column("monthly_usd_minor", sa.BigInteger()),
                        sa.column("annual_discount_bps", sa.Integer()), sa.column("credits", sa.Integer()),
                        sa.column("project_limit", sa.Integer()), sa.column("audit_limit", sa.Integer()),
                        sa.column("features", sa.JSON()), sa.column("platforms", sa.JSON()), sa.column("regional", sa.JSON()),
                        sa.column("rollover", sa.Boolean()))
    stamp = datetime.now(timezone.utc).replace(tzinfo=None)
    for slug, name, price, credits, projects, audits, features in CATALOG:
        plan_id = str(uuid4())
        op.bulk_insert(plans, [{"id": plan_id, "created_at": stamp, "updated_at": stamp, "slug": slug, "enabled": True, "current_version": 1}])
        op.bulk_insert(versions, [{"id": str(uuid4()), "created_at": stamp, "updated_at": stamp, "plan_id": plan_id,
                      "version": 1, "name": name, "monthly_usd_minor": price, "annual_discount_bps": 1500,
                      "credits": credits, "project_limit": projects, "audit_limit": audits, "features": features,
                      "platforms": ["chatgpt", "claude", "gemini"], "regional": {}, "rollover": False}])


def downgrade():
    # The schema downgrade removes these tables. Preserve edited catalog records when rolling back only the seed.
    pass
