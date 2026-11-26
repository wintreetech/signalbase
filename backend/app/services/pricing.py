import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import now, transaction
from app.models import ApplicationSetting
from app.models.commerce import ExchangeRate
from app.schemas.commerce import MAX_TOPUP_USD, MIN_TOPUP_USD
from app.utils.records import timestamp

CURRENCIES = {"USD": "US dollar", "EUR": "Euro", "GBP": "British pound", "INR": "Indian rupee",
              "AED": "UAE dirham", "CAD": "Canadian dollar", "AUD": "Australian dollar",
              "SGD": "Singapore dollar", "SAR": "Saudi riyal", "CHF": "Swiss franc",
              "JPY": "Japanese yen", "NZD": "New Zealand dollar"}
DEFAULT_WEIGHTS = {
    "chatgpt:model_api": 2, "claude:model_api": 3, "gemini:model_api": 2,
    "chatgpt:consumer_interface": 2, "gemini:consumer_interface": 2,
    "openai": 10, "keywords": 4, "mentions": 7,
}


def digits(currency):
    return 0 if currency == "JPY" else 2


def round_minor(value):
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def currency_set(value):
    return [code for code in dict.fromkeys(item.strip().upper() for item in value.split(",")) if code in CURRENCIES]


def rate_for(db, currency):
    if currency == "USD":
        return {"rate": "1", "source": "Base currency", "observed_at": None, "stale": False}
    rows = list(db.scalars(select(ExchangeRate).where(ExchangeRate.currency == currency)))
    chosen = next((row for row in rows if row.source == "manual"), None) or next(iter(rows), None)
    if not chosen:
        return None
    stale = chosen.source != "manual" and chosen.observed_at < now() - timedelta(hours=max(96, get_settings().exchange_rate_refresh_hours * 2))
    return {"rate": chosen.rate, "source": "Operator rate" if chosen.source == "manual" else "Frankfurter",
            "observed_at": timestamp(chosen.observed_at), "stale": stale}


def refresh_rates(lock, force=False):
    settings = get_settings()
    if settings.exchange_rate_provider != "frankfurter":
        return 0
    with transaction() as db:
        latest = db.scalar(select(func.max(ExchangeRate.fetched_at)).where(ExchangeRate.source == "frankfurter"))
    if not force and latest and latest > now() - timedelta(hours=settings.exchange_rate_refresh_hours):
        return 0
    try:
        response = httpx.get("https://api.frankfurter.dev/v2/rates", params={"base": "USD"}, timeout=15, follow_redirects=False)
        response.raise_for_status()
        payload = json.loads(response.text, parse_float=Decimal)
        rates = {}
        for item in payload:
            code = item["quote"]
            if code == "USD" or code not in CURRENCIES or item["base"] != "USD":
                continue
            rate = Decimal(item["rate"])
            day = date.fromisoformat(item["date"])
            if rate.is_finite() and 0 < rate <= 1_000_000 and day <= now().date():
                rates[code] = (str(rate), datetime.combine(day, time.min))
        if not rates:
            raise ValueError("No supported rates")
    except (httpx.HTTPError, ValueError, TypeError, KeyError, ArithmeticError):
        raise HTTPException(503, "Exchange rates are temporarily unavailable. Cached prices remain available.") from None
    with transaction() as db:
        lock(db)
        for code, (rate, observed) in rates.items():
            row = db.scalar(select(ExchangeRate).where(ExchangeRate.currency == code, ExchangeRate.source == "frankfurter"))
            if row is None:
                db.add(ExchangeRate(currency=code, source="frankfurter", rate=rate, observed_at=observed, fetched_at=now()))
            elif observed >= row.observed_at:
                row.rate, row.observed_at, row.fetched_at = rate, observed, now()
    return len(rates)


def weights(db):
    settings = db.get(ApplicationSetting, "credit_weights")
    return {**DEFAULT_WEIGHTS, **(settings.value if settings else {})}


def wallet_offer(db):
    setting = db.get(ApplicationSetting, "wallet_rate")
    return {"credits_per_usd": setting.value["credits_per_usd"] if setting else 20,
            "min_usd": MIN_TOPUP_USD, "max_usd": MAX_TOPUP_USD}


def line_credits(rules, line, kind):
    if not line["ceiling"]:
        return 0
    if line["provider"] == "openai":
        return rules["openai"]
    if kind in {"keywords", "mentions"}:
        return rules[kind]
    key = f'{line["platform"]}:{line["method"]}'
    tier = "live" if "/live" in line.get("endpoint", "") else "standard"
    model = line.get("model")
    return rules.get(f"{key}:{model}") or rules.get(f"{key}:{tier}") or rules[key]


def project_calculation(db, body):
    configured = weights(db)
    selected = list(dict.fromkeys(body.platforms))
    keys = [f"{platform}:{body.method}" for platform in selected]
    if any(key not in configured for key in keys):
        raise HTTPException(422, "This collection method is unavailable for one of the selected platforms.")
    repetitions = body.brands * body.prompts * body.runs * body.samples
    breakdown = []
    settings = get_settings()
    for platform in selected:
        # The actual quote and calculator use the same model and route weights.
        method = body.method
        model = getattr(settings, f"dataforseo_{platform}_model") if method == "model_api" else None
        endpoint = "/live" if platform == "gemini" and method == "model_api" else "/task_post"
        weight = line_credits(configured, {"provider": "dataforseo", "platform": platform, "method": method,
                                          "model": model, "endpoint": endpoint, "ceiling": 1}, "analysis")
        breakdown.append({"platform": platform, "answers": repetitions, "credits_per_answer": weight,
                          "credits": repetitions * weight})
    credits = sum(item["credits"] for item in breakdown)
    offer = wallet_offer(db)
    rate = offer["credits_per_usd"]
    return {"answers": repetitions * len(selected), "credits": credits, "runs": body.runs, "breakdown": breakdown,
            "estimated_usd": (credits + rate - 1) // rate}
