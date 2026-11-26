"""Run a credential-free smoke against a development Compose stack."""
import json
import secrets
from time import monotonic, sleep
from urllib.request import HTTPCookieProcessor, Request, build_opener

origin = "http://localhost:8000/api/v1"
client = build_opener(HTTPCookieProcessor())
headers = {}


def request(path, method="GET", body=None):
    encoded = json.dumps(body).encode() if body is not None else None
    req = Request(origin + path, data=encoded, method=method, headers={"Content-Type": "application/json", **headers})
    with client.open(req, timeout=20) as response:
        return json.load(response)


account = {"email": f"smoke-{secrets.token_hex(5)}@example.com", "password": secrets.token_urlsafe(25), "name": "Local smoke test"}
print("Health:", request("/health"))
request("/auth/register", "POST", account)
login = request("/auth/login", "POST", {key: account[key] for key in ("email", "password")})
headers["X-CSRF-Token"] = login["csrf"]
org = request("/organizations", "POST", {"name": "Local verification"})
project = request(f"/organizations/{org['id']}/projects", "POST", {
    "name": "Public website audit smoke", "brand": "Example", "website": "https://example.com", "category": "Documentation",
})
pid = project["id"]
try:
    job = request(f"/audits/{pid}", "POST")
    limit = monotonic() + 150
    while job["status"] in {"queued", "waiting", "running"} and monotonic() < limit:
        sleep(2)
        job = request(f"/jobs/{pid}/{job['id']}")
    assert job["status"] in {"complete", "failed"}, f"Worker did not resolve the job: {job['status']}"
    if job["status"] == "complete":
        audit = request(f"/audits/{pid}")
        assert audit["pages"], "No pages persisted"
        print("Live public crawl:", len(audit["pages"]), "pages,", audit["score"], "readiness")
    else:
        print("Live public crawl outcome:", job["error"])
    billing = request(f"/billing/workspaces/{org['id']}")
    assert billing["wallet"]["period_used"] == 0 and billing["wallet"]["reserved"] == 0
    assert request(f"/visibility/{pid}")["metrics"]["valid_responses"] == 0
    print("Automatic checkout:", "enabled" if billing["checkout_available"] else "off")
    print("Queued public crawl resolved; customer credit usage: 0")
finally:
    request(f"/projects/{pid}", "DELETE")
    request("/auth/logout", "POST")
