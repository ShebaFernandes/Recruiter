# ENTER GA4 production release

Property 568567986; measurement G-PJ40XFLG60; stream 16510453658. Enhanced measurement remains off. Consent is required before the Google script loads; only fixed route labels and business event names are sent. Admin/recruiter/auth routes are excluded. No candidate identity, form field, document or search text is included. Existing Google login remains unchanged.

The superuser-only Website Analytics dashboard uses aggregate Google Data API reports and retained database records, with explicit source/denominator labels and historical retention limits. Historical traffic caches for five minutes; stale results are labelled; realtime caches separately. Valid empty reports display zero, unavailable reports display unavailable.

Keyless authentication uses the external-account configuration in this folder, IMDSv2, pool enter-analytics-aws/provider enter-ec2, and the existing service account enter-analytics-reader@enter-514614.iam.gserviceaccount.com. Federation is restricted to AWS account 431988153216 and role ENTER-Mumbai-Test-EC2-Role. No private key is used. The final backend image successfully retrieved all six historical report groups and realtime as its non-root user on the existing Docker network.

The external-account configuration is non-secret metadata. Mount it read-only on the backend and set GOOGLE_APPLICATION_CREDENTIALS; enable reporting with ENTER_ANALYTICS_ENABLED=true. Never include local SSH test adapters in production. The frontend image changes only the existing CSP directives needed for Google Analytics, preserving pinned runtime routing.

Business counts use retained records. Talent Network resubmissions/deletions are not an immutable historical ledger. Automatic Google signup redirects are included in exact DB registration counts but do not emit a browser registration event. Cross-source conversion ratios are directional, not visitor conversion probabilities.

Pre-activation validation: 678 frontend tests and 247 backend tests passed; lint, TypeScript, frontend production build and the 48-job source contract passed. The initial stale local baseline drift was reconciled by starting from current GitHub main 5b5b817; its live drift gate passed. Activation requires the exclusive deployment lock, a fresh verified off-host backup/readback/isolated restore, a repeated drift check and preservation of existing Compose configuration. The user explicitly authorized making Analytics live in this chat.

## Compact dashboard — 9 December 2026

Release `enter-compact-analytics-20261209-r1` keeps the existing reporting, keyless authentication, permissions and consent intact. The compact light/dark dashboard adds metric switching, date presets including Yesterday, actual equal-length previous-period comparisons, chart tooltips, ranked bars and device distribution. Empty Google reports remain zero; API failures remain unavailable. Independent Google requests run concurrently; existing cache durations and database count queries are preserved. No public frontend runtime or other admin section changes.

Validation: 686 frontend tests, 267 backend tests, lint and production build passed. Locked pre-activation drift, fresh encrypted off-host backup/readback/isolated restore, immediate activation drift and post-deployment checks passed. Live seven-group reporting and realtime returned successfully; database counts matched their queries. Historical reports still had no rows while realtime reported one active visitor. Evidence and rollback: `/var/lib/enter-compact-analytics-20261209-r1/`.
