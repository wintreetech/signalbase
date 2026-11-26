from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING

from fastapi import HTTPException


def serialize(record, *fields):
    result = {}
    for field in fields:
        value = getattr(record, field)
        result[field] = timestamp(value) if isinstance(value, datetime) else value
    return result


def timestamp(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None


def micro(value):
    return int((Decimal(str(value)) * 1_000_000).to_integral_value(rounding=ROUND_CEILING))


def dollars(value):
    return round(value / 1_000_000, 6) if value is not None else None


def require(value, message="Resource does not exist."):
    if value is None:
        raise HTTPException(404, message)
    return value
