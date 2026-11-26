# Signalbase SaaS upgrade

## Repository review

Signalbase already runs as a separate Next.js frontend and FastAPI backend with PostgreSQL, Redis, and Celery. Customer routes use the existing organization and project permissions. The supplier spend ledger already serializes cost reservations and preserves uncertain outcomes. The current site has an illustrative product preview and workspace analytics, with a single light workspace theme. The existing plan tiers are administrative labels. There is no pricing catalog, subscription invoice, settlement history, exchange-rate cache, or customer credit ledger in this repository.

The requested existing checkout was located in the Lexihive source tree. The new application uses a Python adapter for its hosted checkout and verified inquiry pattern. Merchant values are configuration only. The automatic payment environment switch and operator switch both start off. Manual invoicing and settlement use separate backend routes.

## Implementation phases

1. Add PostgreSQL records for versioned plans, regional prices, exchange-rate snapshots, subscriptions, invoices, settlement records, credit grants, reservations, and ledger entries. Default money is USD and all invoice amounts use integer minor units. Converted catalog prices are indicative.
2. Add the pricing calculator, tenant plan request, invoice download, manual settlement, lifecycle transitions, and financial reporting. Tie credits to the existing provider authorization transaction without exposing supplier ceilings to customer screens.
3. Port the hosted payment form, authenticating callbacks and reconciling paid status through a provider inquiry. Require explicit operator enablement. Do not send live transactions during development.
4. Upgrade the marketing and workspace design system, then add reusable currency and theme preferences, a pricing page, subscription views, and guided setup.
5. Verify migrations, role checks, invoice and settlement idempotency, credit conservation, explicit payment switches, provider mocks, responsive layouts, and the browser workflow. Record production dependencies and rollout choices in the implementation status.
