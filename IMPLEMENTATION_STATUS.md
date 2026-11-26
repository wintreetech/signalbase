# Implementation status

## Premium SaaS upgrade

| Area | Status |
| --- | --- |
| Public experience | Responsive navigation, interactive illustrative preview, pricing, calculator, currency selection, and sitemap implemented. |
| Workspace experience | Original Signalbase theme, collapsible navigation, workspace and project selection, guided setup, metric filters, trend, and competitor leaderboard implemented. |
| Product guidance | Public tour, resumable workspace walkthrough, and administrator walkthrough implemented. |
| Commercial services | One-time USD wallet invoices from $10 to $1,000, configurable purchase rate, indicative FX conversions, manual settlement, searchable operator wallet adjustments, and finance reporting. Existing subscription records retain their terms. |
| Wallet | Credit allocation, holds, consumption, releases, expiry, and top-ups implemented alongside supplier budget checks. |
| Hosted checkout | Ported existing integration with neutral labels, two default-off switches, signed callbacks, inquiry verification, and duplicate settlement protection. Live merchant testing remains pending. |
| Commercial launch | Requires merchant setup, legal invoices and tax review, plan economics validation, provider validation, and commercial data licensing review. |

| Module | Status | Delivery and verification |
| --- | --- | --- |
| Public marketing site | Implemented and tested | Original product site, feature and solution pages, contact form, and public checker entry point. Responsive browser test passes. |
| Authentication | Implemented and tested | Registration, login, Argon2id, CSRF, sessions, and recovery. Email flows use controlled delivery in tests. Live SMTP requires operator configuration. |
| Organization management | Implemented and tested | Organizations, roles, project limits, account tiers, PDF branding, and suspension. |
| Team management | Implemented and tested | Invitations can grant project access on acceptance. Admins can copy, replace, or revoke pending links, and invited users can switch to the correct account. API and browser tests cover scoped viewer access and grant removal. |
| Project onboarding | Implemented and tested | Project details, company and market settings, public audit, draft suggestions, prompt approval, and explicit cost confirmation. |
| Website crawler | Implemented and tested | Public HTML, robots rules, extraction, IP validation, redirects, caching, and queue progress. Live public crawl verified against example.com. |
| Prompt research | Implemented but awaiting live API validation | Local prompt drafts and CSV import are tested. OpenAI research and DataForSEO keyword and mention datasets use provider adapters. |
| Prompt tracking | Implemented and tested | Draft, approve, edit, duplicate, pause, import, archive, topic assignment, and detail performance. |
| AI response collection | Implemented but awaiting live API validation | Model replies and supported scraped observations. Worker fixtures cover Standard submission, polling, deduplication, partial failure, raw persistence, and uncertain outcomes. |
| Visibility analytics | Implemented and tested | Versioned v1 scoring, cohort filters, matched history, platform views, and insufficient-data states. |
| Brand detection | Implemented and tested | Aliases, domain matching, ordered positions, recommendation cues, and evidence correction. Rule-based matching remains sensitive to ambiguous names. |
| Competitor intelligence | Implemented but awaiting live API validation | Manual tracking, visibility comparison, competitor gaps, ranked wins, and OpenAI suggestions for review. |
| Citation tracking | Implemented and tested | Provider sources, textual URLs, domain ownership, links, and citation-rate calculation. Fixtures reflect documented payloads. |
| Source intelligence | Implemented and tested | Cited domains and pages, dates and occurrences, ownership and provenance. |
| Sentiment | Implemented but awaiting live API validation | Automated excerpt-based scoring and authorized OpenAI review. The application preserves the evidence for each stored classification. |
| Topic analytics | Implemented and tested | Topic CRUD, prompt membership, and comparable coverage tables. |
| Historical analytics | Implemented and tested | Matched prompt, method, targeting, and model cohorts. The dashboard explains when samples lack a comparable history. |
| GEO audits | Implemented and tested | Technical, structured data, content, and authority signals with score, evidence, and suggested fixes from sampled pages. |
| Recommendations | Implemented but awaiting live API validation | Rules from collected evidence and audit findings. Authorized OpenAI suggestions require matching excerpts. |
| Free visibility checker | Implemented but awaiting live API validation | Bounded crawl and optional funded single ChatGPT observation, cached per domain with IP and email quotas and a separate daily cap. Turnstile is optional and needs live configuration. |
| Automated monitoring | Implemented and tested | Explicit recurring approval, time zones, budget checks, retries, cancellation, and job history. Disabled by default. |
| Reporting | Implemented and tested | PDF, Excel, CSV, organization logo for PDFs, expiring revocable sharing, and snapshots from stored data. |
| Usage management | Implemented and tested | Account and project allowances, activity records, reportable provider consumption, and reconciled costs. |
| API cost management | Implemented and tested | Atomic reservations, global/operator/provider switches, approvals, period and tenant budgets, user quotas, and manual reconciliation. |
| Super admin | Implemented and tested | User and workspace policy, integration configuration status, jobs, usage, budgets, health, reports, contact inbox, and audit events. External metadata probe awaits credentials. |
| Security and audit logging | Implemented and tested | CSRF, authorization, tenant isolation, SSRF controls, spreadsheet safety, operational retention, and audit events. Production penetration and operational load tests remain pending. |
| Deployment | Implemented and tested | Independent builds, PostgreSQL migrations, local six-service Compose stack, TLS reverse proxy example, and backup documentation. Commercial deployment remains pending. |

## Blocked by external dependency

- Live DataForSEO and OpenAI request validation requires provider accounts, supported models, pricing ceilings, and explicit approval to use credits. The automated suites used isolated provider fixtures. Paid integration calls remain disabled in the default deployment.
- Real email delivery and Turnstile validation require operator credentials and approved host configuration.
- Commercial hosting requires operator authorization, vendor data licensing review, and completed production security and privacy review.

## Pending implementation or expansion

- Optional future provider adapters and Claude consumer-interface collection. Claude model replies are supported by the implemented adapter.
- JavaScript rendering for websites that supply core content only after client-side execution, broader schema property validation, and richer audit checks for readability and content freshness.
- Advanced competitor or entity disambiguation, externally delivered monitoring notifications, customer-facing share-link analytics, and a dedicated administrator paid-test screen. Approved paid contract validation is available through the workspace and the opt-in CLI.
- Formal tenant-wide erasure tooling, independent load and penetration testing, and jurisdiction-specific privacy and terms. Retention cleanup covers expired operational records and terminal raw provider data.
