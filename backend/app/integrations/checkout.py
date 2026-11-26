import hashlib
import hmac
import ipaddress
import re
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from app.core.config import get_settings
from app.models import ApplicationSetting
from app.services.pricing import currency_set

PAYMENT_ID = re.compile(r"^[0-9]{1,32}$")
CHECKSUM = re.compile(r"^[0-9a-fA-F]{32}$")
REF = re.compile(r"^[0-9a-f]{64}$")
TOKEN = re.compile(r"^[A-Za-z0-9._~+/-]+=*$")
AMOUNT = re.compile(r"^([0-9]{1,8})\.([0-9]{2})$")
_token_lock = Lock()
_token_cache: tuple[str, float, str] | None = None


@dataclass(frozen=True)
class Merchant:
    origin: str
    public_api: str
    member: str
    key: str
    route: str
    currencies: tuple[str, ...]
    token: str
    brand: str
    mode: str


def is_https_endpoint(value, *, origin=False):
    try:
        parts = urlsplit(value)
        host = parts.hostname or ""
        if not (parts.scheme == "https" and "." in host and not parts.username and not parts.password
                and not parts.query and not parts.fragment and parts.port in {None, 443}):
            return False
        if origin and parts.path not in {"", "/"}:
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return not host.endswith((".localhost", ".local", ".internal"))
    except ValueError:
        return False


def configured_merchant():
    settings = get_settings()
    origin = settings.payment_gateway_origin.strip().rstrip("/")
    public_api = settings.payment_public_api_url.strip().rstrip("/")
    currencies = tuple(code for code in currency_set(settings.payment_gateway_currencies) if code in {"USD", "EUR"})
    values = [settings.payment_gateway_member_id, settings.payment_gateway_signing_key, settings.payment_gateway_route_type]
    if not all(value and value.strip() == value and "|" not in value for value in values):
        return None
    if not currencies or not is_https_endpoint(origin, origin=True) or not is_https_endpoint(public_api, origin=True):
        return None
    return Merchant(origin, public_api, *values, currencies, settings.payment_gateway_auth_token.strip(),
                    settings.payment_gateway_card_brand, settings.payment_gateway_mode)


def policy(db):
    row = db.get(ApplicationSetting, "checkout_policy", populate_existing=True)
    armed = bool(row and row.value.get("armed"))
    allowed = get_settings().payments_enabled
    merchant = configured_merchant()
    return {"environment_enabled": allowed, "armed": armed, "configured": bool(merchant),
            "available": bool(allowed and armed and merchant),
            "currencies": list(merchant.currencies) if merchant and allowed and armed else []}


def require_merchant(db):
    if not policy(db)["available"]:
        raise HTTPException(503, "Automatic payments are paused. You can request an invoice for manual payment.")
    return configured_merchant()


def checksum(*fields):
    # The hosted payment protocol requires this exact legacy digest. It is never used for account credentials.
    return hashlib.md5("|".join(fields).encode(), usedforsecurity=False).hexdigest()


def cents(text):
    match = AMOUNT.fullmatch(text) if isinstance(text, str) else None
    if not match:
        raise HTTPException(422, "The payment response amount is invalid.")
    return int(match[1]) * 100 + int(match[2])


def form_amount(amount):
    whole, fraction = divmod(amount, 100)
    return f"{whole}.{fraction:02d}"


def checkout_form(merchant, invoice, attempt, client_ip):
    try:
        address = ipaddress.ip_address(client_ip)
        shopper_ip = str(address.ipv4_mapped or address) if address.version == 6 else str(address)
    except ValueError:
        raise HTTPException(422, "A valid connection IP is required for checkout.") from None
    amount = form_amount(invoice.amount_minor)
    reference = attempt.reference
    prefix = f"{merchant.public_api}/api/v1/billing/gateway"
    redirect = f"{prefix}/return/{reference}"
    data = {"memberId": merchant.member, "totype": merchant.route, "language": "ENG", "amount": amount,
            "currency": invoice.currency, "TMPL_AMOUNT": amount, "TMPL_CURRENCY": invoice.currency,
            "paymentType": "DB", "paymentBrand": merchant.brand, "paymentMode": merchant.mode,
            "ip": shopper_ip, "merchantTransactionId": reference, "merchantRedirectUrl": redirect,
            "notificationUrl": f"{prefix}/notify/{reference}", "orderDescription": f"Signalbase invoice {invoice.number}",
            "checksum": checksum(merchant.member, merchant.route, amount, reference, redirect, merchant.key)}
    return {"forward_url": f"{merchant.origin}/transaction/Checkout", "fields": data}


def verify_callback(merchant, body, reference, *, hosted=False):
    identifier, amount, digest = (body.get(key, "") for key in ("paymentId", "amount", "checksum"))
    field = "status" if hosted else "transactionStatus"
    status = body.get(field, "")
    if not all(isinstance(item, str) for item in (identifier, amount, digest, status)):
        raise HTTPException(422, "The payment response fields are invalid.")
    if not PAYMENT_ID.fullmatch(identifier) or not CHECKSUM.fullmatch(digest) or body.get("merchantTransactionId") != reference:
        raise HTTPException(422, "The payment reference does not match.")
    if (hosted and not re.fullmatch(r"[A-Za-z0-9_]{1,64}", status)) or (not hosted and status not in {"Y", "N", "P"}):
        raise HTTPException(422, "The payment status is invalid.")
    if not hmac.compare_digest(digest.lower(), checksum(identifier, reference, amount, status, merchant.key)):
        raise HTTPException(400, "The payment response signature is invalid.")
    return identifier, cents(amount)


def provider_post(merchant, path, data, token=None):
    headers = {"AuthToken": token} if token else {}
    try:
        with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
            return client.post(merchant.origin + "/transactionServices/REST/v1/" + path, data=data, headers=headers)
    except httpx.RequestError:
        raise HTTPException(503, "Payment verification is temporarily unavailable. Your invoice remains open.") from None


def merchant_token(merchant, force=False):
    global _token_cache
    if merchant.token:
        token = merchant.token
    else:
        with _token_lock:
            cache_key = hashlib.sha256((merchant.origin + "|" + merchant.member + "|" + merchant.key).encode()).hexdigest()
            if not force and _token_cache and _token_cache[0] == cache_key and _token_cache[1] > monotonic():
                return _token_cache[2]
            response = provider_post(merchant, "authToken", {"authentication.memberId": merchant.member, "authentication.sKey": merchant.key})
            result = response_json(response)
            token = result.get("AuthToken") or result.get("authToken")
            if isinstance(token, str) and len(token) <= 8192 and TOKEN.fullmatch(token):
                _token_cache = (cache_key, monotonic() + 3300, token)
    if not isinstance(token, str) or len(token) > 8192 or not TOKEN.fullmatch(token):
        raise HTTPException(503, "The payment gateway did not issue an authentication token.")
    return token


def response_json(response):
    if not response.is_success:
        raise HTTPException(503, "Payment verification is temporarily unavailable. Your invoice remains open.")
    try:
        value = response.json()
        if not isinstance(value, dict):
            raise ValueError
    except (TypeError, ValueError):
        raise HTTPException(503, "Payment verification returned an invalid response.") from None
    return value


def inquiry(merchant, identifier):
    data = {"authentication.memberId": merchant.member, "authentication.checksum": checksum(merchant.member, merchant.key, identifier),
            "paymentType": "IN", "idType": "PID", "paymentId": identifier}
    response = provider_post(merchant, "inquiry", data, merchant_token(merchant))
    if response.status_code in {401, 403} and not merchant.token:
        response = provider_post(merchant, "inquiry", data, merchant_token(merchant, force=True))
    return response_json(response)
