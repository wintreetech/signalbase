import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from app.core.config import get_settings
from app.utils.records import micro

BASE = "https://api.dataforseo.com/v3/ai_optimization"
PLATFORMS = {"chatgpt": "chat_gpt", "claude": "claude", "gemini": "gemini"}
PENDING = {20100, 40601, 40602}
URL_PATTERN = re.compile(r"https?://[^\s<>()\[\]{}\"]+", re.I)


class ProviderError(Exception):
    def __init__(self, message, *, uncertain=False, raw=None):
        super().__init__(message)
        self.uncertain = uncertain
        self.raw = raw


@dataclass
class ProviderResult:
    state: str
    raw: dict
    task_id: str | None = None
    actual: int | None = None


def get_base(platform, method):
    part = "llm_scraper" if method == "consumer_interface" else "llm_responses"
    return f"{PLATFORMS[platform]}/{part}"


def provider_endpoint(platform, method):
    suffix = "live" if platform == "gemini" and method == "model_api" else "task_post"
    return f"{get_base(platform, method)}/{suffix}"


def post_payload(line, tag):
    if "payload" in line:
        return line["payload"]
    if line["method"] == "consumer_interface":
        text = line["text"].replace("%", "%25").replace("+", "%2B")
        return {"keyword": text, "location_name": line["country"], "language_code": line["language"], "tag": tag}
    return {"user_prompt": line["text"], "model_name": line["model"], "max_output_tokens": 800,
            "web_search": line["web_search"], "tag": tag}


def request(endpoint, payload=None):
    settings = get_settings()
    try:
        with httpx.Client(timeout=settings.api_request_timeout_seconds, trust_env=False,
                          auth=(settings.dataforseo_login, settings.dataforseo_password)) as client:
            if payload is None:
                response = client.get(f"{BASE}/{endpoint}")
            else:
                response = client.post(f"{BASE}/{endpoint}", json=[payload])
        if response.status_code in {401, 403}:
            raise ProviderError("DataForSEO denied access. Check its credentials and permissions.")
        if response.status_code >= 500:
            raise ProviderError(f"DataForSEO returned HTTP {response.status_code}.", uncertain=True)
        response.raise_for_status()
        raw = response.json()
        if not isinstance(raw, dict):
            raise ValueError
        return raw
    except httpx.HTTPStatusError as error:
        raise ProviderError(f"DataForSEO rejected the request with HTTP {error.response.status_code}.",
                            uncertain=error.response.status_code not in {400, 404, 422, 429}) from None
    except (httpx.RequestError, ValueError):
        raise ProviderError("The DataForSEO request outcome could not be verified.", uncertain=True) from None


def money(value):
    if isinstance(value, (float, int)) and 0 <= value < 1000:
        return micro(value)
    return None


def parse(raw, phase, expected_id=None):
    tasks = raw.get("tasks")
    task = tasks[0] if isinstance(tasks, list) and len(tasks) == 1 and isinstance(tasks[0], dict) else {}
    code = task.get("status_code", raw.get("status_code"))
    task_id = task.get("id")
    if expected_id and expected_id != task_id:
        raise ProviderError("DataForSEO returned an unexpected task identifier.", uncertain=True, raw=raw)
    actual = money(raw.get("cost"))
    if actual is None:
        actual = money(task.get("cost"))
    if code in PENDING and task_id and raw.get("status_code") == 20000:
        return ProviderResult("submitted", raw, task_id)
    if raw.get("status_code") == 20000 and code == 20000 and task.get("result"):
        return ProviderResult("complete", raw, task_id, actual if (actual or phase != "poll") else None)
    if isinstance(code, int) and code not in PENDING and code != 20000:
        return ProviderResult("failed", raw, task_id, actual)
    raise ProviderError("DataForSEO returned an unexpected or incomplete result.", uncertain=True, raw=raw)


class DataForSEO:
    def models(self, platform):
        raw = request(f"{PLATFORMS[platform]}/llm_responses/models")
        if raw.get("status_code") != 20000:
            raise ProviderError("DataForSEO rejected the model capability request.")
        # This endpoint is free metadata. Prices and model IDs still require operator review.
        return result_items(raw)

    def submit(self, line, tag):
        endpoint = line["endpoint"]
        raw = request(endpoint, post_payload(line, tag))
        return parse(raw, "post" if endpoint.endswith("task_post") else "live")

    def poll(self, line, task_id):
        if not re.fullmatch(r"[a-zA-Z0-9-]{8,128}", task_id):
            raise ProviderError("Invalid provider task identifier.", uncertain=True)
        base = get_base(line["platform"], line["method"])
        suffix = "task_get/advanced" if line["method"] == "consumer_interface" else "task_get"
        return parse(request(f"{base}/{suffix}/{task_id}"), "poll", task_id)


def canonical_citation(url):
    try:
        if any(ord(char) < 32 for char in url) or len(url) > 3000:
            return None
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
            return None
        domain = parts.hostname.rstrip(".").encode("idna").decode().lower()
        if not domain or "." not in domain or any(c in domain for c in (" ", "\\")):
            return None
        host = domain if parts.port in {None, 80, 443} else f"{domain}:{parts.port}"
        query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                           if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid"}])
        return urlunsplit((parts.scheme, host, parts.path or "/", query, "")), domain.removeprefix("www.")
    except (ValueError, UnicodeError):
        return None


def objects(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def result_items(raw):
    return objects((objects(raw.get("tasks")) or [{}])[0].get("result"))


def normalize(raw, method):
    result = (result_items(raw) or [{}])[0]
    texts, sources = [], []
    scraper = method == "consumer_interface"
    sources.extend(objects(result.get("sources")) if scraper else [])
    for item in objects(result.get("items")):
        if scraper and item.get("type") in {"chat_gpt_text", "gemini_text"}:
            value = item.get("markdown") or item.get("original_text") or item.get("text")
            if isinstance(value, str):
                texts.append(value)
            sources.extend(objects(item.get("sources")))
        elif not scraper and item.get("type") == "message":
            for section in objects(item.get("sections")):
                if section.get("type") == "text" and isinstance(section.get("text"), str):
                    texts.append(section["text"])
                    sources.extend(objects(section.get("annotations")))
    answer = "\n\n".join(texts).strip()[:100_000]
    citations = {}
    for source in sources:
        url = source.get("direct_url") or source.get("url")
        pair = canonical_citation(url) if isinstance(url, str) else None
        if pair:
            href, domain = pair
            title = source.get("title")
            citations[href] = {"url": href, "domain": domain,
                               "title": title[:500] if isinstance(title, str) else None, "kind": "provider"}
    for found in URL_PATTERN.findall(answer):
        pair = canonical_citation(found.rstrip(".,;:!?"))
        if pair:
            href, domain = pair
            citations.setdefault(href, {"url": href, "domain": domain, "title": None, "kind": "text_url"})
    return {"answer": answer, "model": result.get("model_name") or result.get("model"),
            "provider_time": result.get("datetime"), "input_tokens": result.get("input_tokens"),
            "output_tokens": result.get("output_tokens"), "web_search": result.get("web_search"),
            "citation_status": "available" if any(c["kind"] == "provider" for c in citations.values()) else "unavailable",
            "citations": list(citations.values())[:300]}
