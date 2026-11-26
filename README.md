# Signalbase

Signalbase is a full-stack AI visibility and GEO workspace. Track prompts, collect AI answers through DataForSEO, inspect brands and citations, audit a public website, and export reports from recorded observations. The application starts with an empty database. The marketing preview is labeled illustrative.

## Local setup

Install Docker Desktop or Docker Engine with the Compose plugin. From the project root run:

```bash
docker compose up --build
```

- Web application at http://localhost:3000
- REST API health at http://localhost:8000/api/v1/health
- Interactive API specification at http://localhost:8000/docs

Compose starts PostgreSQL, Redis, FastAPI, a Celery worker, Celery Beat, and Next.js. The backend applies Alembic migrations on startup. PostgreSQL and Redis are on the Compose network. The web and API ports bind to loopback.

Start with registration and sign in. Create an organization and project, run a website audit, and review prompt suggestions. Project setup, public-page crawling, dashboard reads, and reports from stored results make zero paid AI requests.

Choose a one-time $10–$1,000 USD top-up at `/pricing`. Workspace administrators can request a PDF invoice and see balance, reservations, and activity in Credit wallet. Operators confirm a verified payment in Administration → Invoices and can adjust balances and pricing in Administration → Credits. Automatic payments are off by default and require separate backend and administrator switches. [Commercial operations and payment setup](docs/COMMERCIAL_OPERATIONS.md)

Open `/tour` for a public walkthrough. New accounts see the full product walkthrough on first sign-in to the workspace. The header’s **Product walkthrough** icon reopens it. The administrator header has a walkthrough for wallet rates, invoices, payments, and service health.

## Deploy to Render

For a short trial, deploy the [free Render demo](docs/DEPLOYMENT.md#free-render-demo) using `render.free.yaml`.

Connect the repository to a Render Blueprint using the root `render.yaml`. Follow the [Render deployment guide](docs/DEPLOYMENT.md#deploy-to-render) for the public URL, operator setup, and launch checks.

## Independent development

Use Node.js 24 and Python 3.12. Run PostgreSQL and Redis and create a PostgreSQL database for the application. Copy each `.env.example` to its respective directory when configuring that service. The frontend's default API is `http://localhost:8000/api/v1`.

```bash
cd frontend
npm ci
npm run dev
```

```bash
cd backend
python -m venv .venv
```

Activate on Windows PowerShell with `.\.venv\Scripts\Activate.ps1` or on macOS/Linux with `source .venv/bin/activate`. Then run:

```bash
python -m pip install -r requirements.lock.txt
alembic upgrade head
uvicorn app.main:app --reload --no-access-log
```

Run the worker and scheduler in separate terminals in `backend`:

```bash
celery -A app.workers.celery:celery worker --loglevel=INFO --concurrency=5
celery -A app.workers.celery:celery beat --loglevel=INFO
```

On Windows use `--pool=solo` for local Celery worker development. Compose uses the Linux worker pool.

## Configuration

Set `DATABASE_URL`, `REDIS_URL`, `FRONTEND_URL`, and `CORS_ORIGINS` for your environment. In production use `APP_ENV=production`, `SECURE_COOKIES=true`, HTTPS, and a random `AUTH_SECRET`. Generate a secret locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Set it only in the backend's secret store or ignored environment file.

Provider credentials belong in `backend/.env`. DataForSEO requires its API login and password. Set the approved models and operator cost ceilings for each collection mode. OpenAI enrichment requires an API key, supported model, and cost ceiling. Paid requests and scheduled monitoring default to disabled. Start with low budgets and follow the [provider setup](docs/THIRD_PARTY_APIS.md).

Provision the first operator from `backend` using the interactive CLI:

```bash
python -m scripts.create_admin admin@example.com
```

For Compose use `docker compose exec backend python -m scripts.create_admin admin@example.com`. The browser-based operator area is `/admin`.

## Repository

```text
frontend/       Next.js pages, workspace features, typed REST client, and Playwright
backend/        FastAPI, provider clients, analytics, Celery, migrations, and pytest
infrastructure/ TLS reverse proxy configuration
docs/           Architecture, API contracts, deployment, usage, and verification
docker-compose.yml
```

- [Implementation status](IMPLEMENTATION_STATUS.md)
- [User guide](docs/USER_GUIDE.md)
- [Deployment and database backups](docs/DEPLOYMENT.md)
- [Testing](docs/TESTING.md)
- [Security and production prerequisites](docs/SECURITY.md)
