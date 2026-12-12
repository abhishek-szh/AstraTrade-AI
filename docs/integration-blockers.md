# Integration blockers

| Capability | Status | Evidence needed to clear |
|---|---|---|
| OAuth exchange | BLOCKED | Upstox Developer App key/secret and a broker-accepted redirect URI. Account owner completes login and any OTP/approval on Upstox. A successful authorized token exchange plus authorized profile read clears the gate. |
| Real profile, cash, holdings, positions, orders | BLOCKED | Successful responses for each read with an authorized token. For the legacy Analytics Token route, verify registered static IP for account-specific reads. |
| NSE instrument search, historical data and stream | BLOCKED | Allowed search and history calls and an authenticated market-hours WebSocket session. Capture non-sensitive results, timestamp consistency, and reconnect evidence. |
| Market-data forward paper and realistic ML | BLOCKED | Authorized historical data covering relevant conditions, complete actual-cost inputs, and authenticated market-hours feed verification. Existing model training is local research on synthetic data. |
| Sandbox submission and cancellation | BLOCKED | A valid sandbox credential and an authorized rehearsal. Preserve redacted submission and cancellation evidence. |
| Live activation | BLOCKED | Written verification of unattended buy and delivery sell permission, current broker and regulatory rules, enforceable allocation, operational drills, and explicit separate authorization. The live adapter remains disabled. |

Enter credentials only through local process environment or the hidden launcher prompts. Use the exact callback URL accepted by Upstox. If the console rejects HTTP loopback, configure a controlled HTTPS callback and matching `ASTRA_PUBLIC_ORIGIN` before attempting authorization. [Upstox OAuth](https://upstox.com/developer/api-documentation/authentication/) · [Upstox authorization](https://upstox.com/developer/api-documentation/authorize/)

