# Testing

From `backend`, activate the virtual environment and run `python -m pytest -q`. The suite applies Alembic migrations to a temporary SQLite database, replaces paid provider submissions in test cases, and exercises auth, grants, tenant isolation, crawler validation, scoring, spending, reports, and schedules. To exercise PostgreSQL, assign a dedicated disposable database to `SIGNALBASE_TEST_DATABASE_URL`. Tests delete records in Signalbase tables before each case.

From `frontend`, run `npm ci`, `npx playwright install chromium`, then `npm test`. Playwright starts a backend fixture on port 8001 and the frontend on port 3001. The browser suite covers registration, team invitation acceptance and project grants, onboarding, wallet funding, audits, AI collection, reporting, and public navigation. The isolated backend substitutes the provider and crawler. Set `SIGNALBASE_BROWSER_PATH` to use a locally installed Chromium-compatible browser. `npm run build` validates deployable frontend output.

For manual test server orchestration, start `node tests/start-backend.mjs` from `frontend`. In another terminal set `NEXT_PUBLIC_API_BASE_URL=http://localhost:8001/api/v1` and run `npm run dev -- --port 3001`. Set `SIGNALBASE_TEST_WEB=http://localhost:3001` for `npm test` to use those servers.

A healthy local Compose stack can be checked with `python backend/scripts/smoke_local.py` from the root. It creates an isolated local test workspace, queues a crawl of example.com, and verifies that it makes zero paid provider requests. The project is archived afterward.

## Provider validation

The automated suites use fixtures. Check real credentials, model support, pricing, spending limits, and provider terms before running a dedicated live verification project. Select one prompt and one platform, inspect the returned estimate, and authorize the request in the workspace. Capture the job ID, provider task ID, collection provenance, and normalized result. Repeat against each required adapter individually. This workflow incurs external credits only after approval.

The optional CLI uses the same API and limits. Set `ENABLE_LIVE_PROVIDER_TESTS=true` in the invoking shell, then run `python -m scripts.validate_live PROJECT_ID USER_EMAIL --prompt-id PROMPT_ID --platform chatgpt --max-credits 3` from `backend`. For legacy installations without customer credit enforcement, use `--max-usd` instead. It prompts for the sign-in password and explicit approval for one estimated execution. Standard jobs may still be pending after the CLI's two-minute observation window. Use Monitoring with the printed job ID.
