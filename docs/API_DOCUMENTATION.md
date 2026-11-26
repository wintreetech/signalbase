# API contract

The full contract is published at /docs and /openapi.json. The paths here are relative to /api/v1. Session cookies authenticate application requests. Use the `csrf` from login or `GET /auth/me` in the `X-CSRF-Token` header for authenticated mutations. Errors return an HTTP status, a human-readable detail, and an `X-Request-ID` header.

| Use | Endpoints and inputs |
| --- | --- |
| Account | `POST /auth/register` accepts name, email, and password. `POST /auth/login` accepts email and password. `GET /auth/me`, `POST /auth/logout`, and `/auth/sessions` cover session operations. |
| Organizations and team | `GET/POST /organizations`, `/organizations/{id}/members`, `/organizations/{id}/invitations`, and project grants under a member. |
| Projects | `POST /organizations/{id}/projects` creates a project and brand. Read, patch, or archive via `/projects/{id}`. Brand details are under `/brands/{id}`. |
| Research and tracking | `/prompts/{id}`, `/topics/{id}`, and `/competitors/{id}` list and create project records. Prompt subroutes provide draft generation, CSV import, and duplication. |
| Analysis | `POST /projects/{id}/estimates` accepts collection method, platform, prompt IDs, and execution options. `POST /projects/{id}/runs` requires the estimate ID and `authorized: true`. |
| Progress | `GET /jobs/{project}` returns recent jobs. Read individual progress via `GET /jobs/{project}/{job}`. Cancellation is a POST to its `/cancel` subroute. |
| Observations | `GET /visibility/{id}`, `/platforms`, `/ai-responses/{id}`, `/citations/{id}`, and `/sentiment/{id}`. Use method, platform, and bounded dates. The response explorer adds evidence, text, model, and page filters. |
| Website and recommendations | `POST /audits/{id}` queues public-page analysis. GET returns the latest result and crawl findings. `/recommendations/{id}` returns evidence-backed suggestions and their workflow status. |
| Scheduling | `GET/PUT /monitoring/{id}` reads or authorizes a schedule. Enablement requires a fresh estimate for uncached collection. |
| Reports | `GET/POST /reports/{id}` lists and snapshots reports. The download subroute selects `pdf`, `xlsx`, or `csv`. Organization administrators can list, create, and revoke expiring shares. |
| Operations | `/usage/{organization}`, `/settings`, `/admin`, and `/health` expose scoped pricing, policy, account, health, and audit information. |
| Public | `/public/checks/config`, `POST /public/checks`, `GET /public/checks/{id}`, and `POST /public/contact`. All public checks observe operator permissions. |

Project identifiers are scoped to the operator's organization memberships and individual project grants. Tenant identifiers alone do not grant access. Invalid filters and input produce 422. Insufficient permission produces 403 or 404. Duplicate or conflicting changes produce 409. Disabled integrations and missing credentials produce actionable 503 errors.
