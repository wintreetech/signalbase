# Database schema

| Domain | Tables | Ownership and execution |
| --- | --- | --- |
| Accounts and access | `users`, `user_sessions`, `account_tokens`, `organizations`, `organization_members`, `invitations`, `project_grants` | One membership per user and organization. Non-admin project access requires an explicit grant. |
| Monitoring configuration | `projects`, `brands`, `brand_aliases`, `competitors`, `topics`, `prompts`, `monitoring_schedules` | Prompts and topics belong to projects. Role, provider, and tier rules are validated by API and workers. |
| Durable execution | `cost_estimates`, `analysis_jobs`, `usage_logs`, `application_settings` | One job per approved estimate and one usage record per paid line. Usage rows represent reserved, submitted, reconciled, and uncertain spend. |
| Observation evidence | `ai_responses`, `response_entities`, `citations` | One normalized response per execution line. Evidence keys and links are unique within an observation. |
| GEO and output | `website_crawls`, `website_pages`, `recommendations`, `reports`, `shared_report_links` | Crawl metadata stores findings. Reports contain immutable snapshots. Share tokens expire independently. |
| Operational records | `audit_logs`, `rate_buckets`, `public_checks`, `contact_messages` | Operator and public workflows use isolated records. |

Foreign keys protect ownership and relationships. Project filtering uses indexed project, method, platform, and response time; usage uses date/status indexes. Project and prompt archive actions preserve history. Report snapshots and normalized observations remain available under tenant policy. The maintenance task removes expired credentials, links, rate buckets, and public cache entries, plus terminal raw provider JSON after `DATA_RETENTION_DAYS`. Backups and formal project erasure are operator-managed.
