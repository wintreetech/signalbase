# Security

Account passwords use Argon2id. Session and account recovery tokens are stored as hashes. Cookies are HTTP-only and use SameSite=Lax. Authenticated mutations require a session-specific CSRF header. API writes validate explicit browser origins and JSON schemas. Account recovery tokens are single use. Login probes use a dummy password hash for unknown accounts. Rate buckets are atomically updated in the database.

Organization membership and project grants control every customer read and write. Viewer roles have read-only access. The worker rechecks permissions before dispatch. Report sharing is an explicit organization-administrator action with separate expiring, revocable tokens. Use the same site for the browser and REST API in production.

Crawls are limited to public HTTP or HTTPS on ordinary web ports and the audited domain. DNS results must all be public. Each request connects to a validated IP, supplies the original TLS server name and Host header, and checks redirects before following them. Crawl limits, response size limits, robots parsing, no proxy switching, and domain restrictions bound the worker. External content and provider responses are rendered as plain text. Spreadsheet exports neutralize formula-like values.

Provider credentials come from backend environment settings. Logs include request IDs, matched route templates, status codes, and timing. Disable Uvicorn access logs to keep report and account tokens out of URLs in infrastructure logs. Apply log redaction at reverse proxies and observability collectors. Exclude raw response JSON from customer APIs and exports.

Before a commercial deployment, review endpoint and dependency security, external egress restrictions, reverse proxy rate limits, role and reporting policies, data retention contracts, privacy and terms content, and provider redistribution rights. The app's guardrails are one layer of egress and spend defense. Use vendor purchase controls and an egress policy that denies infrastructure ranges.
