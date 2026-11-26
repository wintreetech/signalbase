from collections import deque
from hashlib import sha256
import json
from time import monotonic, sleep
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
import httpx
from protego import Protego

from app.core.config import get_settings
from app.crawlers.urls import UnsafeURL, normalize_website, resolve_public, site_host

AGENT = "SignalbaseBot"
MAX_BYTES = 1_000_000
AI_AGENTS = ["GPTBot", "OAI-SearchBot", "ClaudeBot", "Google-Extended", "Googlebot"]
SCHEMA_TYPES = {"Organization", "LocalBusiness", "Product", "Article", "Person", "FAQPage", "BreadcrumbList", "WebSite"}


def fetch(url, domain, limit=MAX_BYTES, allowed=None):
    settings = get_settings()
    trail = []
    for _ in range(6):
        url = normalize_website(url)
        parts = urlsplit(url)
        if site_host(url) != domain:
            raise UnsafeURL("A redirect left the audited domain.")
        if allowed and not allowed(url):
            raise UnsafeURL("The website's robots.txt disallows this page.")
        port = 443 if parts.scheme == "https" else 80
        address = resolve_public(parts.hostname, port)
        netloc = f"[{address}]" if ":" in address else address
        if port != 80 and parts.scheme != "https":
            netloc += f":{port}"
        pinned = urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))
        for attempt in range(2):
            try:
                # Connect to the validated address and verify TLS against the original host.
                with httpx.Client(timeout=httpx.Timeout(settings.crawler_timeout_seconds, connect=5),
                                  follow_redirects=False, trust_env=False) as client:
                    with client.stream("GET", pinned, headers={"Host": parts.hostname,
                                       "User-Agent": f"{AGENT}/1.0", "Accept": "text/html,text/plain,application/xml",
                                       "Accept-Encoding": "identity"},
                                       extensions={"sni_hostname": parts.hostname}) as response:
                        status, headers = response.status_code, response.headers
                        if status in {301, 302, 303, 307, 308} and headers.get("location"):
                            trail.append({"url": url, "status": status})
                            url = urljoin(url, headers["location"])
                            break
                        if status in {502, 503, 504} and attempt == 0:
                            sleep(0.3)
                            continue
                        data = bytearray()
                        started = monotonic()
                        for chunk in response.iter_bytes(chunk_size=8192):
                            if monotonic() - started > settings.crawler_timeout_seconds:
                                raise UnsafeURL("The website response took too long.")
                            data.extend(chunk[:max(0, limit - len(data))])
                            if len(data) >= limit:
                                break
                        return {"url": url, "status": status, "headers": dict(headers),
                                "body": data.decode(response.encoding or "utf-8", errors="replace"),
                                "redirects": trail}
            except (httpx.HTTPError, LookupError):
                if attempt == 1:
                    raise UnsafeURL("The public webpage could not be reached.") from None
                sleep(0.3)
    raise UnsafeURL("The website redirected too many times.")


def summarize_meta(soup):
    data = {}
    for tag in soup.find_all("meta"):
        key = tag.get("name") or tag.get("property")
        if key and tag.get("content"):
            data[key.lower()] = str(tag["content"])[:500]
    return data


def extract_schema(soup):
    results, invalid = [], 0

    def visit(item, depth=0):
        if depth > 7 or len(results) >= 50:
            return
        if isinstance(item, list):
            for child in item[:50]:
                visit(child, depth + 1)
        elif isinstance(item, dict):
            kinds = item.get("@type", [])
            kinds = [kinds] if isinstance(kinds, str) else kinds
            for kind in kinds if isinstance(kinds, list) else []:
                if isinstance(kind, str):
                    kind = kind.rsplit("/", 1)[-1]
                    results.append({"type": kind[:80], "supported": kind in SCHEMA_TYPES,
                                    "name": str(item.get("name") or item.get("headline") or "")[:200],
                                    "has_url": bool(item.get("url") or item.get("@id")),
                                    "has_main_entity": bool(item.get("mainEntity"))})
            visit(item.get("@graph"), depth + 1)

    for node in soup.select('script[type="application/ld+json"]')[:30]:
        try:
            visit(json.loads(node.get_text()[:200_000]))
        except (ValueError, RecursionError):
            invalid += 1
    return results[:50], invalid


def parse_page(response, domain):
    url, status, body = response["url"], response["status"], response["body"]
    data = {"redirects": response["redirects"], "content_type": response["headers"].get("content-type", ""),
            "robots": response["headers"].get("x-robots-tag", ""), "internal_links": [], "external_links": []}
    if status != 200 or ("html" not in data["content_type"].lower() and "<html" not in body[:1000].lower()):
        return data
    soup = BeautifulSoup(body, "html.parser")
    meta = summarize_meta(soup)
    canonical = soup.select_one('link[rel="canonical"]')
    schema, invalid_schema = extract_schema(soup)
    internal, external, contact = set(), set(), set()
    for link in soup.select("a[href]")[:600]:
        href = link.get("href", "")
        if href.startswith(("mailto:", "tel:")):
            contact.add(href[:150])
        try:
            target = normalize_website(urljoin(url, href))
        except UnsafeURL:
            continue
        (internal if site_host(target) == domain else external).add(target)
    for element in soup(["script", "style", "noscript", "template", "svg", "nav", "footer", "header"]):
        element.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    content = " ".join(main.stripped_strings)
    data.update(title=soup.title.get_text(" ", strip=True)[:300] if soup.title else "",
                description=meta.get("description", ""), headings={f"h{n}": [tag.get_text(" ", strip=True)[:200]
                    for tag in main.find_all(f"h{n}", limit=30)] for n in range(1, 4)},
                text=content[:20_000], word_count=len(content.split()),
                faq_questions=[tag.get_text(" ", strip=True)[:160] for tag in main.select("h2, h3")
                               if tag.get_text(strip=True).endswith("?")][:20],
                canonical=urljoin(url, canonical["href"])[:2000] if canonical and canonical.get("href") else None,
                robots=" ".join(filter(None, [data["robots"], meta.get("robots"), meta.get("googlebot")])),
                og={key: value for key, value in meta.items() if key.startswith("og:")},
                schema=schema, invalid_schema=invalid_schema, author=meta.get("author"),
                published=meta.get("article:published_time"), modified=meta.get("article:modified_time"),
                internal_links=sorted(internal)[:200], external_links=sorted(external)[:100],
                contact=sorted(contact)[:20])
    return data


def crawl(website, *, max_pages=None, progress=None):
    settings = get_settings()
    limit = max_pages or settings.crawler_max_pages
    root = normalize_website(website)
    domain = site_host(root)
    origin = f"{urlsplit(root).scheme}://{urlsplit(root).netloc}"
    robots = Protego.parse("")
    info = {"robots_status": None, "sitemaps": [], "llms_txt": False, "sitemap_status": None}
    try:
        response = fetch(origin + "/robots.txt", domain, 100_000)
        status = response["status"]
        info["robots_status"] = status
        if status == 200:
            robots = Protego.parse(response["body"])
            info["robots_directives"] = response["body"][:8000]
            info["sitemaps"] = list(robots.sitemaps)[:25]
        elif status not in {404, 410}:
            raise UnsafeURL("The website's robots policy could not be verified.")
    except UnsafeURL:
        raise UnsafeURL("The website's robots policy could not be verified.") from None
    info["ai_agents"] = {agent: robots.can_fetch(root, agent) for agent in AI_AGENTS}

    def allowed(url):
        return robots.can_fetch(url, AGENT)

    if not allowed(root):
        raise UnsafeURL("The website's robots.txt disallows this crawl.")
    for kind, url in [("sitemap_status", origin + "/sitemap.xml"), ("llms_txt", origin + "/llms.txt")]:
        if not allowed(url):
            continue
        try:
            response = fetch(url, domain, 150_000, allowed=allowed)
            status = response["status"]
            if kind == "llms_txt":
                info[kind] = status == 200 and "html" not in response["headers"].get("content-type", "").lower()
            else:
                info[kind] = status
                if status == 200 and "<urlset" in response["body"] and url not in info["sitemaps"]:
                    info["sitemaps"].append(url)
        except UnsafeURL:
            pass
    queue, seen, hashes, pages = deque([(root, 0)]), {root}, set(), []
    crawl_started = monotonic()
    crawl_delay = robots.crawl_delay(AGENT) or 0.15
    while queue and len(pages) < limit and monotonic() - crawl_started < 115:
        url, depth = queue.popleft()
        if not allowed(url):
            continue
        if pages:
            if crawl_delay > 10:
                break
            sleep(crawl_delay)
        try:
            response = fetch(url, domain, allowed=allowed)
            data = parse_page(response, domain)
            checksum = sha256((data.get("text") or response["body"]).encode()).hexdigest()
            data["duplicate_content"] = checksum in hashes
            hashes.add(checksum)
            page = {"url": response["url"], "depth": depth, "status": response["status"], "data": data,
                    "content_hash": checksum}
            if depth < settings.crawler_max_depth:
                for target in data["internal_links"]:
                    if target not in seen and len(seen) < max(100, limit * 8):
                        seen.add(target)
                        queue.append((target, depth + 1))
        except UnsafeURL as error:
            page = {"url": url, "depth": depth, "status": None, "data": {"error": str(error)}, "content_hash": None}
        pages.append(page)
        if progress:
            progress(min(95, round(100 * len(pages) / limit)))
    info["pages_limited"] = bool(queue)
    return info, pages
