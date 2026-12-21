# Admin candidate importer — prepared, not deployed

Canonical source is based on GitHub main `8876cbc6`. Root unfinished development work is preserved. This feature has not been activated on Mumbai, and no real sheet submissions, resumes or production business records were imported during preparation.

## Workflow

A Superadmin or a Member with Candidates section access opens Candidates → Import candidates, pastes a Google Sheets tab URL, and loads a private snapshot. Only that gid is read. The first row supplies unique column names. Common headings from the supplied Hiring Drive form are pre-matched; all mappings are reviewable. Changing a mapping requires a refreshed preview before confirmation. Original formatted cell values, headings, source row numbers, timestamps and resolved rich-text resume links are retained in private receipts, including unmapped columns. Preview is paginated at 50 rows, bounded to 5,000 candidates/60 columns/8 MiB per snapshot. Larger sheets must be split explicitly; no silent truncation.

The preview shows duplicate email, invalid and ready counts. Confirmation records the acting staff user and time, then Start import sends one CSRF-protected row request at a time. The admin can pause/return, review results and retry failed files. An interrupted row can be reclaimed after a ten-minute lease; concurrent requests cannot process the same batch row. A transaction advisory lock serializes final writes across batches. Duplicate email checks include case-insensitive login names, account emails and profile emails, run both before download and immediately before creation; the unique login name protects a simultaneous website signup. Existing accounts/profiles are skipped, even if they have no profile. Existing application records are never edited, linked, replaced or created by this workflow.

Each new candidate requires an accessible PDF/DOCX Drive resume that passes the platform's size/signature and fail-closed malware scanning checks. Failed download/scan means no new candidate. Clean originals are copied into existing private storage and made available through existing permission-scoped View/Download actions. No external resume extraction, AI processing, email, verification, invitation, notification or job application is triggered. Google Docs/folders/unsupported formats are reported for correction. Drive sharing and download restrictions are honored; arbitrary user URLs/redirects are never fetched.

New candidate accounts have unusable passwords, no staff privileges and no email verification or website-consent evidence. Profiles are marked submitted for the Candidates list but have no fabricated website submission timestamp; their source is explicitly recorded as an external sheet submission. Numeric fields only receive unambiguous compatible values; ambiguous CTC ranges/experience strings/availability remain verbatim in Original sheet submission, rather than being guessed. This does not promise that every source column becomes a structured Candidates-list column. Original sheet answers are additionally shown in the candidate detail page to users with private-career-answer access. Normal profile deletion cascades the imported receipt and uses the existing resume cleanup outbox. Imported records are excluded from the thirty-day unfinished-signup cleanup; standard candidate retention still applies.

## One-time private Google setup (required before real imports)

The application's Google connection is separate from any connected ChatGPT Google Drive account. No credentials/tokens from ChatGPT are reused or extracted. No broadening of the existing candidate sign-in OAuth scopes is needed.

1. An authorized Google Cloud administrator enables the Google Sheets API and Google Drive API and provides a dedicated service account for this importer.
2. Provision its credential JSON privately on the server, read-only for the API container user. Set `CANDIDATE_IMPORT_GOOGLE_CREDENTIALS` to its **container path**, using a read-only secret mount. Never put credential JSON in Git, the admin form, logs, the database or a chat message. Keep existing private S3/scanner configuration intact.
3. The UI displays the connection's service-account email. A file owner gives that address **Viewer** access to the intended sheet and resume files/containing folder. The account need not be given access to other files. Do not make candidate documents public. API calls request only `spreadsheets.readonly` and `drive.readonly` scopes.
4. Verify a synthetic sheet and PDF/DOCX through the real Google API/scanner/private-storage path before importing business data. Restricted resumes must remain failures.

Google references: [Sheets read with bounded ranges and field masks](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/get), [Drive download permissions and media download](https://developers.google.com/workspace/drive/api/guides/manage-downloads).

## Deployment preparation

Additive migration `0083_candidate_sheet_import` creates two new receipt tables only. It does not rewrite existing users, candidate profiles, applications, jobs or catalog files. Source manifest must match. Before a separately authorized Mumbai activation, follow production/README.md: latest main, reconcile drift, shared deployment lock, fresh verified backup/readback/isolated restore, preserve runtime settings/previous services and all protected data fingerprints. Configure the private connection above. Run migrations using the new API image and ensure any ancillary-retention command also uses this updated source. Do not reverse data-bearing import tables after any real import. Verify no jobs/applications or existing profiles change during activation. No production test mail or real candidate import is needed for activation checks.

## Local preview

`scripts/run_candidate_import_preview.py` reads the approved root preview settings, forces local database `enter_candidate_import_preview`, disables external processing/email and Google credentials, and uses only `http://127.0.0.1:8010/admin/`. No alternate website preview port is opened. Run migrate/check/backend subcommands with the already installed locked production environment. Local screenshots use synthetic rows only.

Validation results are recorded below after the complete production suite finishes. Real Google credentials were unavailable in this preparation, so Google access is tested with mocked responses; real private Google integration remains a setup/acceptance requirement, not a verified claim.

## Verified preparation results

- Standard `make production-verify`: 666 backend passed, 8 existing skips; 699 frontend passed; frontend lint and production build passed; 387 asset references, none missing.
- Final importer-focused regression after the non-atomic storage-boundary annotation and extra private-download test: 27 passed. Includes a real two-thread PostgreSQL duplicate race, interruption leases, source preservation, existing application/profile preservation, restricted/malformed/oversized resume failures, rollback cleanup, CSRF, role/recovery gates and private resume downloads.
- Changed importer Python/test files pass Ruff; Django check and `makemigrations --check --dry-run` pass.
- Local browser verified the Candidates import link, connection-setup state, matched dropdowns, original answers, ready/duplicate/invalid preview counts and explicit confirmation. Screenshot uses synthetic candidate data only.
- No production activation, business imports, existing-data deletion, Drive sharing change or emails. Real Google credentials and a real API integration test remain prerequisites before live use.


## Candidates section includes Member importing — follow-up

Following the clarified requirement, there is **no separate Import candidates checkbox**.
Giving a Member Candidates access through the existing Team → Access controls also
allows importing. The Import candidates action is shown **only inside the Candidates
list**, not as a separate main navigation item or on Career applications. No existing
Member grants are changed automatically by source preparation.

Authorization requires an active staff account, a Member membership containing the
Candidates section, and its current candidate-view/resume-download permissions.
Superadmins retain access. Existing Admin eligibility is unchanged. All checks use
fresh database state, covering direct workspace URLs and every load/preview/confirm/
import/retry request. A final locked check after downloading/scanning prevents new
candidate creation if access was removed during the request. Members can access
only their own import batches. They cannot grant themselves section access.

Staff URLs use `/workspace/candidate-import/`; Superadmins use `/admin/candidate-import/`.
Existing grant management, duplicate skipping, profile/application preservation,
private storage/scanning, source-answer retention and no-email behavior remain intact.
No additional schema migration or new group-wide grant is needed for this follow-up.
Real Google setup and a separately authorized production deployment are still pending.

Focused importer/team/workspace regression: 80 passed. Full backend regression is
recorded after completion below. Shared frontend assets remain unchanged from the
previous verified 699-test frontend/lint/build run.

Final follow-up backend result: **673 passed, 8 existing skips**. Manifest check passes for 54 original jobs and 1,028 canonical files. No production activation, data import, grant mutation or email occurred.
