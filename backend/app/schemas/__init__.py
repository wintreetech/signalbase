from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Platform = Literal["chatgpt", "claude", "gemini"]
Method = Literal["model_api", "consumer_interface"]
Role = Literal["admin", "member", "viewer"]
Intent = Literal["informational", "commercial", "transactional", "comparison",
                 "recommendation", "problem-solving", "local-discovery", "brand-specific"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Register(Input):
    email: EmailStr
    name: Name
    password: Password


class Login(Input):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailInput(Input):
    email: EmailStr


class TokenInput(Input):
    token: str = Field(min_length=20, max_length=128)


class Reset(TokenInput):
    password: Password


class PasswordChange(Input):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class NameInput(Input):
    name: Name


class OrganizationBranding(Input):
    logo: str | None = Field(None, max_length=350000)


class TeamInvite(Input):
    email: EmailStr
    role: Role
    project_ids: list[str] = Field(default_factory=list, max_length=100)


class Grant(Input):
    project_ids: list[str] = Field(default_factory=list, max_length=100)


class RoleInput(Input):
    role: Role


class ProjectInput(Input):
    name: Name
    website: str = Field(min_length=1, max_length=2048)
    brand: Name
    aliases: list[Name] = Field(default_factory=list, max_length=25)
    industry: str = Field("", max_length=120)
    category: str = Field("", max_length=120)
    audience: str = Field("", max_length=120)
    products: list[Name] = Field(default_factory=list, max_length=30)
    country: str = Field("India", min_length=2, max_length=100)
    language: str = Field("en", pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$")
    platforms: list[Platform] = Field(default_factory=lambda: ["chatgpt", "claude", "gemini"], min_length=1, max_length=3)


class PromptInput(Input):
    text: str = Field(min_length=3, max_length=2000)
    intent: Intent = "informational"
    tags: list[Name] = Field(default_factory=list, max_length=15)
    group_name: str = Field("", max_length=100)
    topic_id: str | None = None
    branded: bool = False
    approved: bool = False
    active: bool = True


class PromptImport(Input):
    csv: str = Field(min_length=1, max_length=200_000)


class CompetitorInput(Input):
    name: Name
    domain: str = Field("", max_length=253)
    aliases: list[Name] = Field(default_factory=list, max_length=20)
    approved: bool = True


class EstimateInput(Input):
    kind: Literal["analysis", "enrichment", "keywords", "mentions"] = "analysis"
    prompt_ids: list[str] = Field(default_factory=list, max_length=100)
    platforms: list[Platform] = Field(default_factory=list, max_length=3)
    method: Method = "model_api"
    web_search: bool = False
    use_cache: bool = True
    force_refresh: bool = False
    purpose: Literal["research", "recommendations", "summary", "sentiment"] = "research"


class Approval(Input):
    estimate_id: str
    authorized: Literal[True]


class ScheduleInput(Input):
    frequency: Literal["daily", "weekly", "monthly", "custom"]
    every_days: int = Field(1, ge=1, le=365)
    time_zone: str = Field("UTC", max_length=64)
    local_hour: int = Field(9, ge=0, le=23)
    enabled: bool = False
    estimate_id: str | None = None
    authorized: bool = False


class ReportInput(Input):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    method: Method = "model_api"
    platform: Platform | None = None
    start: str | None = None
    end: str | None = None
    country: str | None = Field(None, max_length=100)
    language: str | None = Field(None, max_length=20)
    topic: str | None = Field(None, max_length=120)
    prompt_id: str | None = Field(None, max_length=36)
    tag: str | None = Field(None, max_length=120)
    summary_job_id: str | None = None


class Correction(Input):
    position: int | None = Field(None, ge=1, le=100)
    recommended: bool
    sentiment: Literal["positive", "neutral", "negative", "mixed", "insufficient context"]


class RecommendationStatus(Input):
    status: Literal["open", "in progress", "completed", "dismissed"]


class ContactInput(Input):
    name: Name
    email: EmailStr
    message: str = Field(min_length=10, max_length=3000)


class PublicInput(Input):
    website: str = Field(min_length=1, max_length=2048)
    brand: Name
    email: EmailStr | None = None
    include_visibility: bool = False
    captcha_token: str | None = Field(None, max_length=2048)


class OrgAdminUpdate(Input):
    tier: Literal["free", "basic", "professional", "agency", "enterprise"]
    suspended: bool
    project_limit: int = Field(ge=0, le=10000)
    monthly_execution_limit: int = Field(ge=0, le=1000000)
    monthly_limit_usd: float | None = Field(None, ge=0)
    platform_access: list[Platform] = Field(max_length=3)


class GlobalSettings(Input):
    paid_enabled: bool
    scheduled_enabled: bool
    checker_enabled: bool
    public_paid_enabled: bool = False
    dataforseo_enabled: bool
    openai_enabled: bool
    daily_limit_usd: float = Field(ge=0)
    monthly_limit_usd: float = Field(ge=0)


class Suspension(Input):
    suspended: bool
    monthly_execution_limit: int | None = Field(None, ge=0, le=1000000)


class Reconciliation(Input):
    actual_usd: float = Field(ge=0, le=1000)
    evidence: str = Field(min_length=8, max_length=1000)


class BudgetInput(Input):
    monthly_limit_usd: float | None = Field(None, ge=0)
