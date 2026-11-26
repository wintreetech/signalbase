"""Add one-time wallet invoices and first-sign-in onboarding."""

import sqlalchemy as sa
from alembic import op


revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("welcome_tour_pending", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("billing_invoices") as batch:
        batch.alter_column("subscription_id", existing_type=sa.String(36), nullable=True)
        batch.add_column(sa.Column("credit_amount", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("topup_request_id", sa.String(36), nullable=True))
        batch.create_unique_constraint("uq_billing_invoice_topup_request", ["topup_request_id"])
        batch.create_check_constraint(
            "ck_billing_invoice_purchase",
            "(subscription_id IS NOT NULL AND credit_amount IS NULL AND topup_request_id IS NULL) OR "
            "(subscription_id IS NULL AND credit_amount IS NOT NULL AND credit_amount > 0 AND topup_request_id IS NOT NULL)",
        )
    _change_lot_expiry(True)


def _change_lot_expiry(nullable):
    with op.batch_alter_table("credit_lots") as batch:
        batch.alter_column("expires_at", existing_type=sa.DateTime(), nullable=nullable)


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT 1 FROM billing_invoices WHERE subscription_id IS NULL LIMIT 1")).first():
        raise RuntimeError("Wallet invoices exist. Restore a pre-migration backup to downgrade.")
    if connection.execute(sa.text("SELECT 1 FROM credit_lots WHERE expires_at IS NULL LIMIT 1")).first():
        raise RuntimeError("Non-expiring credit lots exist. Restore a pre-migration backup to downgrade.")
    _change_lot_expiry(False)
    with op.batch_alter_table("billing_invoices") as batch:
        batch.drop_constraint("ck_billing_invoice_purchase", type_="check")
        batch.drop_constraint("uq_billing_invoice_topup_request", type_="unique")
        batch.drop_column("topup_request_id")
        batch.drop_column("credit_amount")
        batch.alter_column("subscription_id", existing_type=sa.String(36), nullable=False)
    with op.batch_alter_table("users") as batch:
        batch.drop_column("welcome_tour_pending")
