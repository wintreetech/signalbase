# Deployment

## Free Render demo

Use the same Render Hobby workspace and GitHub repository. In the Render Dashboard, choose **New → Blueprint**, select the `main` branch, and use the default Blueprint Path `render.yaml`. Review the plan for `signalbase-demo`, `signalbase-demo-queue`, and `signalbase-demo-postgres`, all on **Free**. Deploy the Blueprint and open the URL shown for `signalbase-demo`. Its `/api/v1/health` endpoint checks API and database readiness.

The web service runs Next.js, FastAPI, and Celery on one instance. You can sign up, follow the tour, create projects, share a Team invitation link, run a website audit, and use workspace credits. Payments, paid collection, and scheduled monitoring start disabled. Render spins down the service after 15 minutes without incoming traffic, which also pauses the job worker. Free PostgreSQL expires after 30 days. Free Render blocks the SMTP port used by Signalbase, so share the Team invitation link directly. [Render free-tier limits](https://render.com/docs/free)

To use `/admin` during the demo, add `SIGNALBASE_ADMIN_EMAIL` and `SIGNALBASE_ADMIN_PASSWORD` as secret environment variables on `signalbase-demo`, then deploy the change. Use a password of at least 12 characters. The service creates the operator account during startup. If you already signed up, use that account's current password to promote it. After successful sign-in, remove both bootstrap variables from the Render service. The operator account stays in PostgreSQL.

## Deploy to Render

The [paid Render Blueprint](../render.paid.yaml) creates a public Next.js web service, a private FastAPI service, a Celery worker, one Celery Beat scheduler, and private PostgreSQL and Key Value instances. The initial region is Singapore. The API applies Alembic migrations before starting, and the web service checks API and database readiness at `/api/v1/health`.

1. Push this repository to a private Git repository accessible to Render. Keep local `.env` files out of Git.
2. Open the [Render Dashboard](https://dashboard.render.com/), choose **New → Blueprint**, and select the repository and branch. Set the Blueprint Path to `render.paid.yaml`.
3. Set `FRONTEND_URL` to the public HTTPS origin you will use, with no path or trailing slash. For the default Render subdomain, use the URL assigned to `signalbase-web`. If the service gets a different subdomain than you expected, correct `FRONTEND_URL` on `signalbase-api` and sync the Blueprint again to update the dependent services. For a custom domain, add it to `signalbase-web` and set `FRONTEND_URL` to the custom origin.
4. Review the resources and estimated cost, then select **Deploy Blueprint**. Render generates the auth secret and injects the internal database and queue connection strings.
5. Open the public URL and confirm `/api/v1/health` returns `"status": "ready"`. Sign up, complete the walkthrough, create a project, run a website audit, and create a Team invite. If the audit stays queued, check the logs for `signalbase-worker` and `signalbase-scheduler`.
6. Open **Shell** on `signalbase-api` and run `python -m scripts.create_admin your-email@example.com` to promote your account. Sign in and open `/admin` to manage workspace credits and check service health.

Add `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` to `signalbase-api` for verification, password recovery, and invitation emails. Use an SMTP provider that supports STARTTLS on port 587. Add DataForSEO and optional OpenAI configuration to the `signalbase-backend` environment group when you are ready for paid data collection. Paid API calls and scheduled monitoring start disabled. Automatic payments start disabled and can be enabled manually later. [Provider setup](THIRD_PARTY_APIS.md) · [Payment controls](COMMERCIAL_OPERATIONS.md)

The Blueprint provisions a fresh database. Move existing application data explicitly if you need it on Render. The [Render pricing page](https://render.com/pricing) lists infrastructure charges separately from AI provider and email charges.

## Deploy with Docker

Use separate frontend and backend images or Compose on an isolated service network. Configure PostgreSQL, Redis, and backup storage according to operational requirements. Only a TLS ingress should be publicly reachable. The Compose file publishes only web and API loopback listeners and keeps PostgreSQL and Redis on the internal service network.

The sample [Caddyfile](../infrastructure/Caddyfile) routes /api/v1 and the API specification to the backend and other requests to the frontend. Supply its hostname as `SIGNALBASE_HOST`. For a same-origin deployment set the frontend build argument `NEXT_PUBLIC_API_BASE_URL=/api/v1`, configure `FRONTEND_URL` and `CORS_ORIGINS` for the HTTPS host, and set `SECURE_COOKIES=true`. Pass the environment values to the frontend at build time. Set a long random `AUTH_SECRET`, configure SMTP delivery for account recovery, and use an application database account with access limited to its dedicated database.

Run `alembic upgrade head` once as a migration step before rolling out the API and workers in multi-replica deployments. Run exactly one Celery Beat scheduler per deployment. Monitor API health, PostgreSQL connectivity, Redis ping, worker leases, failed/uncertain provider requests, and queued jobs.

## Backups

Run the following from a trusted operator shell. Replace the default database and user names with the configured values. Use a fresh compatible PostgreSQL instance for restoration.

```bash
docker compose exec -T postgres pg_dump -U postgres -d ai_visibility -Fc > signalbase.dump
docker compose exec -T postgres pg_restore -U postgres -d ai_visibility --no-owner < signalbase.dump
```

Use a binary-safe shell for these redirections. Encrypt and access-control backups, set an appropriate retention period, and test restores. Keep at least one backup independent of the Compose volume. Record the matching application and migration versions.
