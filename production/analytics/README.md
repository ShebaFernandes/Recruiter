# ENTER GA4 production release

Property 568567986; measurement G-PJ40XFLG60; stream 16510453658. Enhanced measurement remains off. Consent is required before the Google script loads; only fixed route labels and business event names are sent. Admin/recruiter/auth routes are excluded. No candidate identity, form field, document or search text is included. Existing Google login remains unchanged.

The superuser-only Website Analytics dashboard uses aggregate Google Data API reports and retained database records, with explicit source/denominator labels and historical retention limits. Historical traffic caches for five minutes; stale results are labelled; realtime caches separately. Valid empty reports display zero, unavailable reports display unavailable.

Keyless authentication uses the external-account configuration in this folder, IMDSv2, pool enter-analytics-aws/provider enter-ec2, and the existing service account enter-analytics-reader@enter-514614.iam.gserviceaccount.com. Federation is restricted to AWS account 431988153216 and role ENTER-Mumbai-Test-EC2-Role. No private key is used. The final backend image successfully retrieved all six historical report groups and realtime as its non-root user on the existing Docker network.

The external-account configuration is non-secret metadata. Mount it read-only on the backend and set GOOGLE_APPLICATION_CREDENTIALS; enable reporting with ENTER_ANALYTICS_ENABLED=true. Never include local SSH test adapters in production. The frontend image changes only the existing CSP directives needed for Google Analytics, preserving pinned runtime routing.

Business counts use retained records. Talent Network resubmissions/deletions are not an immutable historical ledger. Automatic Google signup redirects are included in exact DB registration counts but do not emit a browser registration event. Cross-source conversion ratios are directional, not visitor conversion probabilities.

Pre-activation validation: 678 frontend tests and 247 backend tests passed; lint, TypeScript, frontend production build and the 48-job source contract passed. The initial stale local baseline drift was reconciled by starting from current GitHub main 5b5b817; its live drift gate passed. Activation requires the exclusive deployment lock, a fresh verified off-host backup/readback/isolated restore, a repeated drift check and preservation of existing Compose configuration. The user explicitly authorized making Analytics live in this chat.
