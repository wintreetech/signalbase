from sqlalchemy import BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint

from app.core.database import Base
from app.models import Record, ref


class Plan(Record, Base):
    __tablename__ = "billing_plans"
    slug = Column(String(40), unique=True, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    current_version = Column(Integer, nullable=False, default=1)


class PlanVersion(Record, Base):
    __tablename__ = "billing_plan_versions"
    __table_args__ = (UniqueConstraint("plan_id", "version"),)
    plan_id = ref("billing_plans", index=True)
    version = Column(Integer, nullable=False)
    name = Column(String(120), nullable=False)
    monthly_usd_minor = Column(BigInteger, nullable=False)
    annual_discount_bps = Column(Integer, nullable=False)
    credits = Column(Integer, nullable=False)
    project_limit = Column(Integer, nullable=False)
    audit_limit = Column(Integer, nullable=False)
    features = Column(JSON, nullable=False)
    platforms = Column(JSON, nullable=False)
    regional = Column(JSON, nullable=False, default=dict)
    rollover = Column(Boolean, nullable=False, default=False)
    policies = Column(JSON, nullable=False, default=dict, server_default="{}")


class ExchangeRate(Record, Base):
    __tablename__ = "billing_exchange_rates"
    __table_args__ = (UniqueConstraint("currency", "source"),)
    currency = Column(String(3), index=True, nullable=False)
    source = Column(String(30), nullable=False)
    rate = Column(String(40), nullable=False)
    observed_at = Column(DateTime, nullable=False)
    fetched_at = Column(DateTime, nullable=False)


class Subscription(Record, Base):
    __tablename__ = "billing_subscriptions"
    org_id = ref("organizations", index=True)
    plan_version_id = ref("billing_plan_versions")
    requested_by = ref("users")
    status = Column(String(24), nullable=False, index=True)
    cycle = Column(String(12), nullable=False)
    price_snapshot = Column(JSON, nullable=False)
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True, index=True)
    next_credit_at = Column(DateTime, nullable=True)
    cancel_at_end = Column(Boolean, nullable=False, default=False)


class Invoice(Record, Base):
    __tablename__ = "billing_invoices"
    __table_args__ = (CheckConstraint(
        "(subscription_id IS NOT NULL AND credit_amount IS NULL AND topup_request_id IS NULL) OR "
        "(subscription_id IS NULL AND credit_amount IS NOT NULL AND credit_amount > 0 AND topup_request_id IS NOT NULL)",
        name="ck_billing_invoice_purchase"),)
    org_id = ref("organizations", index=True)
    subscription_id = Column(String(36), ForeignKey("billing_subscriptions.id", ondelete="CASCADE"), nullable=True, index=True)
    credit_amount = Column(Integer, nullable=True)
    topup_request_id = Column(String(36), unique=True, nullable=True)
    number = Column(String(24), unique=True, nullable=False)
    status = Column(String(16), nullable=False, index=True)
    currency = Column(String(3), nullable=False)
    amount_minor = Column(BigInteger, nullable=False)
    usd_minor = Column(BigInteger, nullable=False)
    rate_snapshot = Column(JSON, nullable=False)
    description = Column(Text, nullable=False)
    paid_at = Column(DateTime, nullable=True)


class Settlement(Record, Base):
    __tablename__ = "billing_settlements"
    invoice_id = ref("billing_invoices", unique=True)
    method = Column(String(20), nullable=False)
    reference = Column(String(140), unique=True, nullable=False)
    amount_minor = Column(BigInteger, nullable=False)
    currency = Column(String(3), nullable=False)
    usd_minor = Column(BigInteger, nullable=False)
    recorded_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    recorded_at = Column(DateTime, nullable=False, index=True)


class Checkout(Record, Base):
    __tablename__ = "billing_checkouts"
    invoice_id = ref("billing_invoices", index=True)
    reference = Column(String(64), unique=True, nullable=False)
    gateway_reference = Column(String(32), unique=True, nullable=True)
    status = Column(String(16), nullable=False)
    expires_at = Column(DateTime, nullable=False)


class CreditLot(Record, Base):
    __tablename__ = "credit_lots"
    org_id = ref("organizations", index=True)
    subscription_id = Column(String(36), ForeignKey("billing_subscriptions.id", ondelete="CASCADE"), nullable=True)
    source_key = Column(String(140), unique=True, nullable=False)
    remaining = Column(Integer, nullable=False)
    expires_at = Column(DateTime, nullable=True)


class CreditHold(Record, Base):
    __tablename__ = "credit_holds"
    __table_args__ = (UniqueConstraint("usage_id", "lot_id"),)
    usage_id = ref("usage_logs", index=True)
    lot_id = ref("credit_lots")
    amount = Column(Integer, nullable=False)
    state = Column(String(16), nullable=False)


class CreditEvent(Record, Base):
    __tablename__ = "credit_events"
    org_id = ref("organizations", index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    event_key = Column(String(150), unique=True, nullable=False)
    kind = Column(String(20), nullable=False)
    amount = Column(Integer, nullable=False)
    description = Column(String(200), nullable=False)
    platform = Column(String(20), nullable=True)
