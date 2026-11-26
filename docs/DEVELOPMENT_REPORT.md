# Signalbase development report

## Local delivery

Signalbase ships a Next.js frontend, a FastAPI REST backend, PostgreSQL migrations, Redis task delivery, and Celery worker and scheduler containers. The application covers registration, organization and project onboarding, website audits, prompt approval, explicit analysis estimates, persisted responses, dashboard filters, reports, and administrator budgets. The public site uses an original design. The only demonstration figures are identified on the product preview.

| Path | Contents |
| --- | --- |
| `frontend/src/app` | Public pages, account flows, project dashboards, and admin routes |
| `frontend/src/features`, `components`, `services` | Workspace UI, forms, filters, charts, and typed HTTP client |
| `backend/app/api`, `models`, `schemas` | REST contracts, tenant policies, and persisted records |
| `backend/app/integrations`, `analytics`, `crawlers` | Provider requests, evidence normalization, scoring, and public crawl |
| `backend/app/services`, `workers`, `migrations` | Jobs, approvals, budgets, scheduling, exports, retention, and migrations |
| `backend/tests`, `frontend/tests` | Isolated API, PostgreSQL, and browser workflows |
| `infrastructure`, `docs` | TLS ingress example and operating reference |
| `docker-compose.yml` | Local service topology and health checks |

## Startup and deployment

Run `docker compose up --build` from the root. Open the web application at localhost:3000 and FastAPI's interactive specification at localhost:8000/docs.

For independent startup use `npm ci` and `npm run dev` in `frontend`. In `backend` make and activate a Python 3.12 virtual environment, then run `python -m pip install -r requirements.lock.txt`, `alembic upgrade head`, and `uvicorn app.main:app --reload --no-access-log`. Start Celery worker and Beat in separate terminals for queued work. [Startup and administrator setup](../README.md)

The environment templates cover the database and broker, frontend API URL, CORS, secure sessions, provider credentials, models, spending ceilings, monitoring, public checker policy, SMTP, and retention. Production uses an HTTPS ingress, a new authentication secret, secure cookies, internal PostgreSQL and Redis, migrations before rollout, and backup procedures. [Backend environment](../backend/.env.example) · [Frontend environment](../frontend/.env.example) · [Deployment](DEPLOYMENT.md)

## Verification

| Check | Result |
| --- | --- |
| Next.js production build | Passed, including TypeScript checks and route compilation |
| Backend automated tests | 28 passed using SQLite and the same 28 passed using an isolated PostgreSQL instance |
| Database migrations | Upgrade through revision 0005 and schema drift check passed on PostgreSQL |
| Docker Compose | All six services healthy. Frontend and API returned HTTP 200. OpenAPI published 71 REST paths. |
| Playwright | 2 passed, including public navigation and registration through fixture-backed collection, filtering, and CSV export |
| Dependency advisories | npm production audit and Python lock audit reported zero known vulnerabilities after updates |
| Live public crawl | A queued crawl of example.com completed and persisted its audit with zero paid provider requests |
| Live paid providers | Awaiting credentials and explicit authorization |

## External validation and limitations

DataForSEO powers model and consumer collection and supplies keyword and mention estimates. OpenAI handles optional structured enrichment. Credentials and approved credits are needed for live validation. The local application uses no paid calls by default. It records collection provenance and samples as observations, and calculates GEO readiness from public website evidence. [Provider setup and licensing](THIRD_PARTY_APIS.md) · [Scoring](VISIBILITY_SCORING.md) · [Cost management](COST_MANAGEMENT.md)

The production review includes formal security, privacy, licensing, and performance checks. The pending matrix records unsupported adapters, crawler and audit limitations, and unfinished operator workflows. [Implementation status](../IMPLEMENTATION_STATUS.md) · [Security](SECURITY.md)
