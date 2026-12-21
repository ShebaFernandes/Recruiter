# Imported candidate dates — Mumbai release, 21 December 2026

Deployed `enter-imported-dates-20261221-r1` from canonical source
`3d7ca0853c465045638292360445238df7b04a4a`. The Admin Candidates list
uses the existing `CandidateImportRow.completed_at` receipt to display
`Imported <date/time>` when a spreadsheet import has no genuine candidate
submission timestamp. Profiles with `submitted_at` continue to display that
original submission date. No candidate field is backfilled or changed.

The change is limited to the backend Admin list display and its tests. There
were no migrations, frontend or worker changes, emails, candidate imports,
job publications, dependency changes or resource increases in this release.
The previous API and image remain available for rollback. Private data and
rollback files remain in `/var/lib/enter-imported-dates-20261221-r1/` on Mumbai.

Local validation passed 759 backend tests (8 existing skips), 704 frontend
tests, frontend lint, production build and asset checks. The reviewed source
manifest, preflight backup/readback/isolated restore, pre-activation drift,
canonical image/source check, unchanged runtime package check, no-migration
gate, protected-record fingerprints, warm handover and independent post-release
drift all passed.

Live read-only acceptance matched all three imported Admin dates to their
receipts and confirmed 20 genuine submission dates display unchanged. The
authenticated production Candidates page visibly showed the three imported
dates alongside genuine dates. All 22 running production containers were
healthy. The release preserved the 3,015 profiles present at activation, 63
Career applications, 3,819 Opportunity applications and 822 import rows.

Only the active backend image, its reviewed source hashes, and the required
Compose/gateway route changed in the live baseline. Existing frontend and
worker images and settings remain unchanged. The prior baseline is in
`history/enter-imported-dates-20261221-r1/`.
