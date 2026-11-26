from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, false

from app.core.database import Base, now, uid


def ref(table, **args):
    return Column(String(36), ForeignKey(f"{table}.id", ondelete="CASCADE"), nullable=False, **args)


class Record:
    id = Column(String(36), primary_key=True, default=uid)
    created_at = Column(DateTime, nullable=False, default=now)
    updated_at = Column(DateTime, nullable=False, default=now, onupdate=now)


class User(Record, Base):
    __tablename__ = "users"
    email = Column(String(320), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    password_hash = Column(Text, nullable=False)
    verified = Column(Boolean, nullable=False, default=False)
    suspended = Column(Boolean, nullable=False, default=False)
    super_admin = Column(Boolean, nullable=False, default=False)
    monthly_execution_limit = Column(Integer, nullable=True)
    currency = Column(String(3), nullable=False, default="USD", server_default="USD")
    preference_language = Column(String(20), nullable=False, default="en", server_default="en")
    theme = Column(String(8), nullable=False, default="system", server_default="system")
    welcome_tour_pending = Column(Boolean, nullable=False, default=False, server_default=false())


class UserSession(Record, Base):
    __tablename__ = "user_sessions"
    user_id = ref("users", index=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class AccountToken(Record, Base):
    __tablename__ = "account_tokens"
    user_id = ref("users", index=True)
    purpose = Column(String(20), nullable=False)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class Organization(Record, Base):
    __tablename__ = "organizations"
    name = Column(String(120), nullable=False)
    tier = Column(String(24), nullable=False, default="free")
    suspended = Column(Boolean, nullable=False, default=False)
    project_limit = Column(Integer, nullable=False, default=5)
    monthly_execution_limit = Column(Integer, nullable=False, default=100)
    monthly_limit = Column(Integer, nullable=True)
    platform_access = Column(JSON, nullable=False, default=lambda: ["chatgpt", "claude", "gemini"])
    logo_url = Column(Text, nullable=True)


class Membership(Record, Base):
    __tablename__ = "organization_members"
    __table_args__ = (UniqueConstraint("org_id", "user_id"),)
    org_id = ref("organizations", index=True)
    user_id = ref("users", index=True)
    role = Column(String(12), nullable=False)


class Invitation(Record, Base):
    __tablename__ = "invitations"
    org_id = ref("organizations", index=True)
    email = Column(String(320), nullable=False)
    role = Column(String(12), nullable=False)
    project_ids = Column(JSON, nullable=False, default=list, server_default="[]")
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class Project(Record, Base):
    __tablename__ = "projects"
    org_id = ref("organizations", index=True)
    name = Column(String(120), nullable=False)
    website = Column(Text, nullable=False)
    domain = Column(String(253), nullable=False)
    industry = Column(String(120), nullable=False, default="")
    category = Column(String(120), nullable=False, default="")
    audience = Column(String(120), nullable=False, default="")
    products = Column(JSON, nullable=False, default=list)
    country = Column(String(100), nullable=False)
    language = Column(String(20), nullable=False)
    platforms = Column(JSON, nullable=False)
    monthly_limit = Column(Integer, nullable=True)
    archived = Column(Boolean, nullable=False, default=False)


class ProjectGrant(Record, Base):
    __tablename__ = "project_grants"
    __table_args__ = (UniqueConstraint("project_id", "membership_id"),)
    project_id = ref("projects", index=True)
    membership_id = ref("organization_members", index=True)


class Brand(Record, Base):
    __tablename__ = "brands"
    project_id = ref("projects", unique=True)
    name = Column(String(120), nullable=False)
    domain = Column(String(253), nullable=False)


class BrandAlias(Record, Base):
    __tablename__ = "brand_aliases"
    __table_args__ = (UniqueConstraint("brand_id", "name"),)
    brand_id = ref("brands", index=True)
    name = Column(String(120), nullable=False)


class Competitor(Record, Base):
    __tablename__ = "competitors"
    __table_args__ = (UniqueConstraint("project_id", "name"),)
    project_id = ref("projects", index=True)
    name = Column(String(120), nullable=False)
    domain = Column(String(253), nullable=False, default="")
    aliases = Column(JSON, nullable=False, default=list)
    approved = Column(Boolean, nullable=False, default=True)


class Topic(Record, Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("project_id", "name"),)
    project_id = ref("projects", index=True)
    name = Column(String(120), nullable=False)


class Prompt(Record, Base):
    __tablename__ = "prompts"
    project_id = ref("projects", index=True)
    topic_id = Column(String(36), ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    text = Column(String(2000), nullable=False)
    intent = Column(String(24), nullable=False)
    tags = Column(JSON, nullable=False, default=list)
    group_name = Column(String(100), nullable=False, default="")
    branded = Column(Boolean, nullable=False, default=False)
    approved = Column(Boolean, nullable=False, default=False)
    active = Column(Boolean, nullable=False, default=True)
    archived = Column(Boolean, nullable=False, default=False)


class Estimate(Record, Base):
    __tablename__ = "cost_estimates"
    project_id = ref("projects", index=True)
    user_id = ref("users", index=True)
    kind = Column(String(24), nullable=False)
    lines = Column(JSON, nullable=False)
    ceiling = Column(Integer, nullable=False)
    pricing_version = Column(String(32), nullable=False)
    expires_at = Column(DateTime, nullable=False)


class Job(Record, Base):
    __tablename__ = "analysis_jobs"
    project_id = ref("projects", index=True)
    user_id = ref("users", index=True)
    estimate_id = Column(String(36), ForeignKey("cost_estimates.id"), unique=True)
    kind = Column(String(24), nullable=False)
    status = Column(String(24), nullable=False, default="queued", index=True)
    progress = Column(Integer, nullable=False, default=0)
    request = Column(JSON, nullable=False, default=dict)
    result = Column(JSON, nullable=False, default=dict)
    error = Column(Text, nullable=True)
    next_at = Column(DateTime, nullable=False, default=now, index=True)
    lease_until = Column(DateTime, nullable=True)
    cancel_requested = Column(Boolean, nullable=False, default=False)


class Usage(Record, Base):
    __tablename__ = "usage_logs"
    __table_args__ = (UniqueConstraint("job_id", "line_number"), Index("ix_usage_date_status", "created_at", "status"))
    job_id = ref("analysis_jobs", index=True)
    project_id = ref("projects", index=True)
    org_id = ref("organizations", index=True)
    user_id = ref("users", index=True)
    line_number = Column(Integer, nullable=False)
    provider = Column(String(24), nullable=False)
    endpoint = Column(String(160), nullable=False)
    ceiling = Column(Integer, nullable=False)
    actual = Column(Integer, nullable=True)
    status = Column(String(24), nullable=False, default="reserved")
    task_id = Column(String(128), nullable=True)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    request_at = Column(DateTime, nullable=True)
    raw = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)


class Response(Record, Base):
    __tablename__ = "ai_responses"
    __table_args__ = (Index("ix_responses_project_cohort", "project_id", "method", "platform", "created_at"),)
    project_id = ref("projects")
    job_id = ref("analysis_jobs", index=True)
    prompt_id = ref("prompts", index=True)
    usage_id = ref("usage_logs", unique=True)
    platform = Column(String(20), nullable=False)
    method = Column(String(24), nullable=False)
    provider = Column(String(24), nullable=False)
    model = Column(String(120), nullable=True)
    country = Column(String(100), nullable=True)
    language = Column(String(20), nullable=True)
    web_search = Column(Boolean, nullable=True)
    prompt_text = Column(Text, nullable=False)
    topic_name = Column(String(120), nullable=True)
    status = Column(String(24), nullable=False)
    answer = Column(Text, nullable=False, default="")
    citation_status = Column(String(20), nullable=False, default="unavailable")
    provider_time = Column(String(80), nullable=True)
    scoring_version = Column(String(24), nullable=False, default="v1")
    error = Column(Text, nullable=True)


class Entity(Record, Base):
    __tablename__ = "response_entities"
    __table_args__ = (UniqueConstraint("response_id", "entity_key"),)
    response_id = ref("ai_responses", index=True)
    entity_key = Column(String(36), nullable=False)
    name = Column(String(120), nullable=False)
    domain = Column(String(253), nullable=False, default="")
    kind = Column(String(16), nullable=False)
    evidence = Column(Text, nullable=False)
    position = Column(Integer, nullable=True)
    recommended = Column(Boolean, nullable=False)
    compared = Column(Boolean, nullable=False, default=False)
    mentions = Column(Integer, nullable=False)
    sentiment = Column(String(24), nullable=False)


class Citation(Record, Base):
    __tablename__ = "citations"
    __table_args__ = (UniqueConstraint("response_id", "url"),)
    response_id = ref("ai_responses", index=True)
    url = Column(Text, nullable=False)
    domain = Column(String(253), nullable=False)
    title = Column(Text, nullable=True)
    kind = Column(String(20), nullable=False)


class Crawl(Record, Base):
    __tablename__ = "website_crawls"
    project_id = ref("projects", index=True)
    job_id = ref("analysis_jobs", unique=True)
    website = Column(Text, nullable=False)
    metadata_json = Column(JSON, nullable=False, default=dict)
    score = Column(Integer, nullable=True)


class Page(Record, Base):
    __tablename__ = "website_pages"
    crawl_id = ref("website_crawls", index=True)
    url = Column(Text, nullable=False)
    depth = Column(Integer, nullable=False)
    status = Column(Integer, nullable=True)
    content_hash = Column(String(64), nullable=True)
    data = Column(JSON, nullable=False)


class Recommendation(Record, Base):
    __tablename__ = "recommendations"
    __table_args__ = (UniqueConstraint("project_id", "fingerprint"),)
    project_id = ref("projects", index=True)
    fingerprint = Column(String(64), nullable=False)
    origin = Column(String(24), nullable=False)
    status = Column(String(20), nullable=False, default="open")
    data = Column(JSON, nullable=False)


class Schedule(Record, Base):
    __tablename__ = "monitoring_schedules"
    project_id = ref("projects", unique=True)
    user_id = ref("users")
    frequency = Column(String(20), nullable=False)
    every_days = Column(Integer, nullable=True)
    time_zone = Column(String(64), nullable=False)
    local_hour = Column(Integer, nullable=False)
    method = Column(String(24), nullable=False)
    platforms = Column(JSON, nullable=False)
    approved_lines = Column(JSON, nullable=False)
    ceiling = Column(Integer, nullable=False)
    enabled = Column(Boolean, nullable=False, default=False)
    next_at = Column(DateTime, nullable=True, index=True)
    last_error = Column(Text, nullable=True)


class Report(Record, Base):
    __tablename__ = "reports"
    project_id = ref("projects", index=True)
    user_id = ref("users")
    title = Column(String(150), nullable=False)
    snapshot = Column(JSON, nullable=False)


class Share(Record, Base):
    __tablename__ = "shared_report_links"
    report_id = ref("reports", index=True)
    token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)


class Audit(Record, Base):
    __tablename__ = "audit_logs"
    actor_id = Column(String(36), nullable=True, index=True)
    org_id = Column(String(36), nullable=True, index=True)
    action = Column(String(80), nullable=False)
    target = Column(String(120), nullable=True)
    details = Column(JSON, nullable=False, default=dict)


class ApplicationSetting(Base):
    __tablename__ = "application_settings"
    key = Column(String(120), primary_key=True)
    value = Column(JSON, nullable=False)


class RateBucket(Base):
    __tablename__ = "rate_buckets"
    key = Column(String(64), primary_key=True)
    bucket = Column(Integer, primary_key=True)
    count = Column(Integer, nullable=False)
    expires_at = Column(DateTime, nullable=True, index=True)


class PublicCheck(Record, Base):
    __tablename__ = "public_checks"
    domain = Column(String(253), unique=True, nullable=False)
    website = Column(Text, nullable=False)
    brand = Column(String(120), nullable=True)
    visibility_requested = Column(Boolean, server_default="false", nullable=False, default=False)
    visibility_job_id = Column(String(36), ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(24), nullable=False, default="queued")
    data = Column(JSON, nullable=False, default=dict)
    expires_at = Column(DateTime, nullable=False)


class Contact(Record, Base):
    __tablename__ = "contact_messages"
    email = Column(String(320), nullable=False)
    name = Column(String(120), nullable=False)
    message = Column(Text, nullable=False)
