# Architecture

The Next.js application calls versioned FastAPI endpoints over HTTP. FastAPI owns authentication, project authorization, validation, and PostgreSQL mutations. Celery executes collection, crawling, and scheduled dispatch over Redis. PostgreSQL contains the authoritative job state and a recoverable work queue. Client polling reads persisted progress.

Responses retain provider payloads and collection provenance. Analytics reads normalized evidence within the authorized project and collection method. Reports snapshot persisted data. All integrations execute server-side. The API and worker use the same transaction and authorization rules.

The browser requests an immutable estimate before starting paid work. The backend locks the budget ledger, reserves by usage line, and commits the job. Celery Beat scans the database for ready jobs. A worker acquires a lease and records an intent to submit before its provider request. Standard provider task IDs are persisted before polling. Recovery resumes safe read operations and holds ambiguous submissions for reconciliation.

The crawler and provider normalizers record evidence independently. Site crawls save HTTP observations and GEO findings. Model and scraper adapters save the original payload and produce structured response, entity, and citation records. Scoring reads these records by project and cohort. It never calls a provider.

The service ships Next.js and FastAPI as independent image builds. PostgreSQL and Redis run on the isolated Compose network. A production TLS ingress can serve them through a common origin. Operational flags and secrets are backend environment inputs. The setup uses a compact relational implementation with compound records for role values, job runs, findings, and budget reservations. See the [schema](DATABASE_SCHEMA.md), [API contract](API_DOCUMENTATION.md), and [deployment](DEPLOYMENT.md).
