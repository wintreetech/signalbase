"""Opt-in live validation through the same authorization and budget flow as the UI."""
import argparse
import json
import os
from getpass import getpass
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("project", help="ID of a dedicated live verification project")
parser.add_argument("email", help="Verification account email")
parser.add_argument("--api", default="http://localhost:8000/api/v1")
parser.add_argument("--kind", choices=["analysis", "enrichment", "keywords", "mentions"], default="analysis")
parser.add_argument("--platform", choices=["chatgpt", "claude", "gemini"], default="chatgpt")
parser.add_argument("--method", choices=["model_api", "consumer_interface"], default="model_api")
parser.add_argument("--prompt-id", help="ID of one approved verification prompt")
limits = parser.add_mutually_exclusive_group(required=True)
limits.add_argument("--max-usd", type=float)
limits.add_argument("--max-credits", type=int)
args = parser.parse_args()
if os.getenv("ENABLE_LIVE_PROVIDER_TESTS", "").lower() != "true":
    parser.error("Set ENABLE_LIVE_PROVIDER_TESTS=true explicitly in this shell to enable live validation.")
address = urlsplit(args.api)
if address.scheme != "https" and not (address.scheme == "http" and address.hostname in {"localhost", "127.0.0.1", "::1"}):
    parser.error("Use HTTPS for an API outside localhost.")
if args.kind == "analysis" and not args.prompt_id:
    parser.error("Select one approved prompt with --prompt-id.")
if args.max_usd is not None and not 0 < args.max_usd < 1000:
    parser.error("Provide a positive per-run USD ceiling.")
if args.max_credits is not None and not 0 < args.max_credits <= 1_000:
    parser.error("Provide a positive per-run credit ceiling.")

client = build_opener(HTTPCookieProcessor())
headers = {"Content-Type": "application/json"}


def request(path, method="GET", body=None):
    payload = json.dumps(body).encode() if body is not None else None
    req = Request(args.api.rstrip("/") + path, data=payload, method=method, headers=headers)
    try:
        with client.open(req, timeout=25) as response:
            return json.load(response)
    except HTTPError as error:
        raise SystemExit(f"HTTP {error.code}: {json.load(error).get('detail', 'request failed')}") from None


credentials = request("/auth/login", "POST", {"email": args.email, "password": getpass("Signalbase password: ")})
headers["X-CSRF-Token"] = credentials["csrf"]
path = f"/projects/{args.project}"
try:
    quote = request(path + "/estimates", "POST", {"kind": args.kind, "platforms": [args.platform], "method": args.method,
                    "prompt_ids": [args.prompt_id] if args.prompt_id else [], "force_refresh": True})
    if not quote["ready"]:
        raise SystemExit(str(quote["reason"]))
    if quote["executions"] != 1:
        raise SystemExit("The estimate must contain exactly one fresh execution.")
    if quote["credits_enforced"]:
        if args.max_credits is None or quote["credits_required"] > args.max_credits:
            raise SystemExit("The credit estimate exceeds this validation run's authorization.")
        print(f"Approve one paid {args.kind} request at up to {quote['credits_required']} credits.")
    else:
        if args.max_usd is None or quote["ceiling_usd"] > args.max_usd:
            raise SystemExit("The USD estimate exceeds this validation run's authorization.")
        print(f"Approve one paid {args.kind} request at up to ${quote['ceiling_usd']:.6f}.")
    if input("Type APPROVE to submit: ") != "APPROVE":
        raise SystemExit("No provider request was submitted.")
    job = request(path + "/runs", "POST", {"estimate_id": quote["id"], "authorized": True})
    print("Job ID:", job["id"])
    deadline = monotonic() + 120
    while job["status"] in {"queued", "running", "waiting"} and monotonic() < deadline:
        sleep(4)
        job = request(f"/jobs/{args.project}/{job['id']}")
    print("Job status:", job["status"])
    if job["error"]:
        print(job["error"])
    if job["status"] != "complete":
        raise SystemExit(1)
finally:
    request("/auth/logout", "POST")
