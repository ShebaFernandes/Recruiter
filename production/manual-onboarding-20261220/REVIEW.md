Manual member onboarding — 20 December 2026

Latest GitHub main: 98caa42e. Reconciled the already deployed Stage 1 resume notice and job-alert health changes from committed revision 6572a3e9. Every pre-existing backend source hash, public asset, catalog record, worker image/source, monitoring digest, route and Compose digest matched the committed reviewed baseline before the invitation change. The additional job_alert_health module is the exact already mounted worker helper; it has no API import side effects. No root development overlays are included.

The six reviewed invitation paths reuse existing candidate accounts under row locks, protect existing credentials/profile/name/username/UserRole, reject privileged/conflicting/deleted/recovery identities, and grant Candidates only for new manually invited Members. Inactive Members can be invited again only by the Superadmin. SMTP failure rolls back grants and tokens. GET does not send mail or grant access. The HTML invitation retains the existing single-use password setup mechanism and a plain-text alternative. Existing Members require Access/Edit instead of duplicate invitation.

Validation: 612 backend tests passed, 8 existing skips; changed Python files pass Ruff. Frontend verification and final deployment receipts are recorded separately. All tests use disposable local data and synthetic mail.

Activation is API-only using the canonical production Dockerfile. Clone the active API configuration, preserve its environment/mounts/limits/health, retain the old API for immediate route rollback, and hand over only after readiness/source checks. Do not run migrations, workers, invitation POSTs, historical reprocessing or mail replay. Recheck the exact live baseline immediately before handover. Store a fresh encrypted backup/readback/isolated restore receipt and verify the seven accounts' profile/credential/access fingerprints before and after.

No Sydney data changes are part of this release. The frontend and both workers stay unchanged.
