from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from app.schemas import Input, Method, Name, Platform

Currency = Literal["USD", "EUR", "GBP", "INR", "AED", "CAD", "AUD", "SGD", "SAR", "CHF", "JPY", "NZD"]
Theme = Literal["light", "dark", "system"]
Money = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]
MIN_TOPUP_USD, MAX_TOPUP_USD = 10, 1000
TopUpDollars = Annotated[int, Field(strict=True, ge=MIN_TOPUP_USD, le=MAX_TOPUP_USD)]


class Preferences(Input):
    currency: Currency
    language: str = Field("en", pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$")
    theme: Theme = "system"


class EstimateCredits(Input):
    brands: int = Field(1, ge=1, le=250)
    prompts: int = Field(10, ge=1, le=1000)
    platforms: list[Platform] = Field(min_length=1, max_length=3)
    runs: int = Field(5, ge=1, le=60)
    samples: int = Field(1, ge=1, le=10)
    method: Method = "model_api"


class SettlementInput(Input):
    currency: Currency
    amount_minor: Money
    reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=100)]
    received_on: date
    confirmed: Literal[True]


class CreditTopUp(Input):
    org_id: str
    amount: int = Field(strict=True, ge=-500000, le=500000)
    reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=80)]
    days: int | None = Field(None, ge=1, le=365)


class WalletPurchase(Input):
    amount_usd: TopUpDollars
    expected_credits: int = Field(strict=True, ge=1, le=1_000_000)
    request_id: UUID


class WalletRate(Input):
    credits_per_usd: int = Field(strict=True, ge=1, le=1000)


class CurrencyOverride(Input):
    rate: Decimal | None = Field(default=None, gt=0, le=1000000, max_digits=18, decimal_places=10)


class CheckoutPolicy(Input):
    armed: bool


class Weights(Input):
    values: dict[str, Annotated[int, Field(strict=True, ge=1, le=1000)]] = Field(max_length=50)


class SubscriptionPolicy(Input):
    action: Literal["cancel", "resume", "suspend"]


class BulkPrompts(Input):
    ids: list[str] = Field(min_length=1, max_length=100)
    action: Literal["approve", "pause", "resume", "archive"]


class OnboardingInput(Input):
    step: int = Field(0, ge=0, le=6)
    workspace: str = Field("", max_length=120)
    website: str = Field("", max_length=2048)
    brand: str = Field("", max_length=120)
    industry: str = Field("", max_length=120)
    audience: str = Field("", max_length=120)
    country: str = Field("India", min_length=2, max_length=100)
    language: str = Field("en", max_length=20, pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$")
    competitors: list[Name] = Field(default_factory=list, max_length=12)
    platforms: list[Platform] = Field(default_factory=lambda: ["chatgpt", "claude", "gemini"], max_length=3)
    prompt: str = Field("", max_length=500)
    cadence: Literal["manual", "weekly", "daily", "custom"] = "manual"
    project_id: str | None = None
