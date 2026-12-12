# Live-readiness review

Live orders are disabled and activation requires separate user authorization. Before proposing activation:

- Obtain written Upstox confirmation for the exact unattended configuration and app permissions, including OAuth expiry, renewals and approvals. Follow broker authorization for delivery sells and preserve required confirmations.
- Verify applicable SEBI and exchange rules and Upstox enforcement. The cited policy applies from 1 April 2026. Confirm registered static IPs, order attribution, rate limits and strategy-registration conditions for this deployment. [SEBI timeline](https://www.sebi.gov.in/legal/circulars/sep-2025/extension-of-timeline-for-implementation-of-sebi-circular-dated-february-04-2025-on-safer-participation-of-retail-investors-in-algorithmic-trading-_96979.html) · [Upstox requirements](https://upstox.com/developer/api-documentation/announcements/algo-trading-circular/) · [Order limits](https://upstox.com/developer/api-documentation/rate-limiting/)
- Verify supported delivery-only order types, scrip eligibility, price/tick rules, broker-enforced segregation and margin restrictions. Estimate fees, transaction taxes and settlement effects before sizing.
- Rehearse partial fills, position and order reconciliation, kill-switch behavior, outages, exposure limits and emergency cancellation. Retain a durable incident timeline and agree who handles broker intervention.
- Confirm data retention and licensing terms and disable use where permission is absent.

Sandbox credentials and read-only market/feed credentials use different environment variables. The sandbox integration tests exercise SDK dispatch with no network. No authenticated sandbox or read-only round trips were performed.

