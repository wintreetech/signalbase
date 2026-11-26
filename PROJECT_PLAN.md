# Project plan

1. Establish an independent Next.js frontend and FastAPI backend with PostgreSQL, Alembic, Redis, and Celery.
2. Implement credential-free signup, sessions, organization roles, project membership, prompt workflows, and audit events.
3. Connect the public-site audit and prompt research to project onboarding. Add an explicit estimate and approval flow for collections and OpenAI enrichment.
4. Persist DataForSEO task IDs, responses, provenance, evidence, and spending. Derive analytics from persisted observations.
5. Connect the project, analysis, audit, monitoring, report, and administration screens to the REST application.
6. Verify migrations, tenant isolation, budget enforcement, provider adapters, the browser workflow, and Compose. Record blocked live and production checks in the implementation status.

## Decisions

The original product name is Signalbase. PostgreSQL is used for deployments. SQLite is allowed for isolated tests and local verification only. Provider credentials and pricing ceilings are backend settings. Paid actions require an immutable approved estimate. Public website audits perform bounded, anonymous, public HTTP reads. Anonymous paid execution remains off by default.
