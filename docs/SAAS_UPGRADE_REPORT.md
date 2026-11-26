# Signalbase SaaS upgrade report

## Delivered

- Redesigned marketing pages, responsive product navigation, an interactive preview, global pricing, and a credit calculator.
- Added a searchable currency selector and persistent light, dark, and system preferences. Account preferences synchronize on sign-in.
- Rebuilt the workspace hierarchy around filters, a compact brand metrics panel, a metric-selectable trend chart, and competitor ranking. The interface uses original Signalbase branding. Empty workspaces display insufficient data.
- Added guided onboarding, a 14-step public and workspace tour, and an 8-step admin walkthrough. The in-app walkthrough resumes from the last step and opens relevant screens. It does not submit payments, run analyses, or enable schedules.
- Implemented versioned plans, monthly and annual pricing, fixed regional prices, exchange-rate overrides, manual settlement, subscription lifecycle, invoice PDFs, credit reservations and usage, and operator financial views.
- Ported the hosted checkout pattern from the existing Lexihive source using neutral labels and server-side payment verification. Automatic checkout is off by default. The separate operator switch is disarmed in the running stack.
- Preserved the existing provider adapters, budget checks, tenant policies, and report exports. Added workspace notifications, bulk prompt actions, prompt detail history, and citation evidence links.

The [upgrade plan](../SAAS_UPGRADE_PLAN.md) records the repository review and rollout sequence. The [implementation status](../IMPLEMENTATION_STATUS.md) records the current limitations.

## Verification results

| Check | Result |
| --- | --- |
| Frontend build | Next.js production build and TypeScript passed. |
| Backend | 31 tests passed on SQLite and 31 on isolated PostgreSQL. PostgreSQL migration and schema drift checks passed through revision 0008. |
| Browser | Five Playwright tests passed. Coverage includes currency conversion, responsive layouts, onboarding, manual subscription activation, credit allocation, the public and in-app tours, and the original audit-to-report workflow. |
| Viewports | The public and workspace layouts were checked at 390, 768, 1280, 1440, and 1920 pixels without horizontal document overflow. |
| Exchange-rate API | Live EUR rate retrieved through Frankfurter and served from the new PostgreSQL-backed cache. |
| Running Docker stack | All six services healthy. The live public crawl completed with zero customer credits consumed, and automatic checkout was confirmed off. |
| Hosted checkout | Fixture tests verified both enable switches, signed notifications, authoritative capture, and one-time settlement. No live payment was submitted. |
| DataForSEO and OpenAI | Existing integrations were exercised with automated fixtures. No paid provider calls were authorized for this upgrade. |

## Screenshots

Account, invoice, and financial screenshots use isolated test fixtures. The public homepage preview also labels its illustrative values.

| Area | Desktop | Mobile or alternate |
| --- | --- | --- |
| Homepage | [Desktop](screenshots/home-1440.png) | [Mobile](screenshots/home-390.png) |
| Pricing and calculator | [Desktop](screenshots/pricing-desktop.png) | [Mobile](screenshots/pricing-mobile.png) |
| Workspace overview | [Desktop](screenshots/dashboard-1440.png) | [Mobile](screenshots/dashboard-390.png) · [Dark](screenshots/dashboard-dark.png) |
| Guided experiences | [Public product tour](screenshots/public-product-tour.png) · [Workspace tour](screenshots/workspace-walkthrough.png) | [Guided setup](screenshots/guided-onboarding.png) |
| Billing | [Pending invoice](screenshots/subscription-pending.png) | [Payments off](screenshots/admin-payments-off.png) · [Financial overview](screenshots/admin-financial-overview.png) |

## Startup and operating requirements

Run `docker compose up --build` from the project root. Independent frontend/backend commands and administrator provisioning are in the [README](../README.md). The frontend serves the app on localhost:3000 and FastAPI on localhost:8000. The backend applies PostgreSQL migrations on startup. Commerce records and preferences were introduced in migration 0006, the editable catalog in 0007, and plan entitlements in 0008.

The backend takes deployment inputs from [backend/.env.example](../backend/.env.example). Use the backend environment and the separate administrator switch when you are ready to set up hosted payments. The [commercial guide](COMMERCIAL_OPERATIONS.md) describes merchant configuration, callback setup, manual activation, and credit semantics.

## Commercial launch checklist

- Confirm the merchant callback URLs, settlement currencies, live credentials, and sandbox-to-live acceptance.
- Reconcile plan prices and credit weights against actual supplier, processing, and operating costs.
- Validate live AI collection and secure egress, production recovery, and performance.
- Review invoice tax and legal requirements, payment dispute procedures, privacy terms, and commercial data licensing.
- Finish expansion items such as notification delivery for all alert types, charts embedded in report PDFs, and advanced audit and analytics refinements. [Implementation status](../IMPLEMENTATION_STATUS.md)
