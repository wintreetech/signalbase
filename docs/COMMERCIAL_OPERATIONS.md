# Commercial operations

## Manual billing

1. A workspace administrator opens Credit wallet, chooses a whole-dollar amount from $10 to $1,000 USD, and requests an invoice.
2. In Administration → Invoices, an operator records the amount, receipt date, and unique reference from a verified external settlement. The recorded currency and amount must exactly match the invoice.
3. The same transaction records the settlement and adds the quoted credits to the workspace wallet. Repeating the confirmation with the same reference returns the existing settlement.
4. A workspace can have one open wallet purchase at a time. After confirmation or withdrawal, the workspace can request another top-up.

The starting rate is 20 credits per US dollar. Administration → Credits controls the rate for new purchases. An issued invoice keeps the original USD amount and credit total. Existing subscription invoices and credit lots remain associated with their original terms. Confirm the legal invoice details and tax treatment before commercial use.

## Display currency

The searchable selector saves the customer’s display currency and synchronizes it with their account. Registering from Pricing carries the selected USD amount through sign-in and guided setup. Wallet invoices are issued in USD.

Frankfurter v2 provides USD exchange rates for indicative conversions. Celery caches supported rates in PostgreSQL. Operators can force a refresh or apply a decimal override in Administration → Currencies. The USD amount remains available when a conversion rate is missing or stale. [Exchange-rate API](https://frankfurter.dev/)

## Automatic payments

Automatic payments ship **off**. The application has two separate switches:

- `PAYMENTS_ENABLED=false` is the backend environment default.
- Administration → Payments starts disarmed. Only a super administrator can arm it, and the backend requires a configured merchant and an enabled environment switch.

When you are ready to enable payment collection, use the merchant values from your existing integration. Put them in the backend environment. The application does not copy merchant credentials between projects.

| Backend variable | Value |
| --- | --- |
| `PAYMENT_GATEWAY_ORIGIN` | The approved HTTPS merchant gateway origin for the chosen environment |
| `PAYMENT_GATEWAY_MEMBER_ID` | Merchant ID |
| `PAYMENT_GATEWAY_SIGNING_KEY` | Working or signing key |
| `PAYMENT_GATEWAY_ROUTE_TYPE` | Exact hosted checkout routing type assigned to the merchant |
| `PAYMENT_GATEWAY_AUTH_TOKEN` | Optional token. With an empty value, the adapter requests a short-lived merchant token. |
| `PAYMENT_GATEWAY_CURRENCIES` | Merchant-approved USD or EUR settlement currencies |
| `PAYMENT_GATEWAY_CARD_BRAND`, `PAYMENT_GATEWAY_MODE` | Hosted form routing values where the merchant requires them |
| `PAYMENT_PUBLIC_API_URL` | Public HTTPS origin that routes browser returns and notifications to this backend |
| `MANUAL_PAYMENT_CURRENCIES` | Comma-separated supported manual settlement currencies, initially USD |

Test the merchant configuration in its test environment before switching to the live origin. Then set `PAYMENTS_ENABLED=true`, restart the backend, and explicitly arm automatic payments in Administration → Payments. Turning off either switch stops new checkout and callback verification. Pending attempts should be reconciled when service resumes. Signalbase uses neutral customer-facing payment labels. The merchant-hosted checkout page is served by the configured gateway.

The hosted form includes an invoice reference and signed amount. Credits are allocated after the backend confirms captured status, payment reference, amount, and currency through payment inquiry. Database uniqueness prevents duplicate settlement and allocation. Reported disputes flag the invoice for review and freeze any unspent credits attached to that payment.

## Credits and supplier spending

`ENFORCE_CUSTOMER_CREDITS=true` enables wallet enforcement. Approving a fresh run reserves available customer credits in the same transaction as the existing supplier cost reservation. Cached observations and stored report downloads use zero credits. A worker records usage for completed requests and releases known unused holds. Unknown supplier outcomes retain their reservation until reconciliation. The credit ledger records grants, holds, consumption, releases, and expiry as distinct events. The wallet’s available balance comes from eligible grant lots.

Purchased credits have no expiry. In Administration → Credits, operators can find any workspace by name, ID, or member email and see available, reserved, and spent credits. Add credits with an optional expiry or remove available credits with a unique adjustment reference. Reserved credits stay attached to their original runs. Workspace access, project limits, and provider spending caps apply independently.

Admin financial views show invoiced amounts, confirmed receipts, credits purchased and used, supplier expenses, and receipts less known supplier costs. The contribution view excludes overhead, taxes, and processing or reversal costs that have not been separately recorded.

## Rollout checks

- Verify the merchant’s public HTTPS callback URLs, USD/EUR approvals, inquiry credentials, and settlement tests before arming checkout.
- Configure legal seller details, applicable taxes, invoice policy, supported manual settlement methods, and privacy terms.
- Validate the wallet rate and credit weights against observed supplier and operating costs.
- Confirm authorization, backup and restore, data rights, customer support, and observability before commercial launch.
