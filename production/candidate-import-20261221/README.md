# Admin candidate importer — deployed 21 December 2026

Deployed as `enter-candidate-import-20261221-r1` from canonical source `ac30283196a8fcb55688b9c1be8d873a696c7ea6`, based on production main `8876cbc6`. Root unfinished development work is preserved. The private Google connection is verified from Mumbai. No real candidates were imported and no emails were sent during deployment. The preparation notes below are retained as implementation history; the current release and public receipts are recorded in production/README.md and production/history/enter-candidate-import-20261221-r1/.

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

`scripts/run_candidate_import_preview.py` reads the approved root preview settings, forces local database `enter_candidate_import_preview`, disables external processing/email and accepts Google access only through the explicitly configured `CANDIDATE_IMPORT_GOOGLE_CREDENTIALS` file, and uses only `http://127.0.0.1:8010/admin/`. No alternate website preview port is opened. Run migrate/check/backend subcommands with the already installed locked production environment. Local screenshots use synthetic rows only.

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


## Bulk PDF/DOCX upload — prepared follow-up

Candidates → Import candidates now includes **Upload resumes** alongside Google
Sheets. Direct file uploads require no Google account or Drive sharing. The same
Superadmin/Member Candidates-access rules apply; there is no separate import grant.

Select up to 25 PDF/DOCX resumes (5 MiB per file, 50 MiB per batch). The browser sends
one file per CSRF-protected request and reports each file's result; a failed file
does not stop the others. Retrying the same file within a batch is idempotent by
content digest. Nothing creates candidate accounts/profiles during this upload or
preview phase. The first confirm step freezes the reviewed data; Start import then
uses the existing resumable, duplicate-checked final creation path.

Each upload passes the existing fail-closed malware scanner before storage or
preview extraction. The original is held in private storage with a durable cleanup
receipt. Basic details are detected locally in an isolated subprocess (15-second
wall timeout, Linux CPU/address-space limits), with no credentials, database access,
network or AI provider. PDF text detection is limited to the first eight pages
(maximum 30-page PDF); DOCX ZIP/XML sizes are bounded. Encrypted, malformed or oversized
files are reported. Image-only/textless files cannot pass resume-content verification and must be replaced with a readable text-based CV.
No OCR or comprehensive resume interpretation is promised by this preview path.

Review/Edit details lets an authorized batch owner correct the name, email and
other mapped details, and open the privately scanned original. Multiple/missing
emails are left blank for correction rather than guessed. Confirmation still
requires explicit review. Existing account/profile emails are skipped, including
case variants and new duplicates appearing after preview. Imported profiles are
Submitted with no invented email verification, website-consent record or job
application. Original scanned bytes are copied to the existing private Resume
storage, with normal View/Download permissions. No mail, external extraction,
recruiter notifications or paid API calls are triggered.

Temporary, unimported upload originals expire after seven days. The durable cleanup
worker defers live preview references, expires only their staging references and
never deletes a file referenced by an imported Resume. Permanent resume copies and
existing candidate/application files remain protected. Uploaded receipts are labelled
Original import details; source sheets continue to retain their original answers.

Additive migration **0084_candidate_import_resume_uploads** adds source/staging fields
to the new import receipt tables only; it does not alter pre-existing business
records. **Production rollout must update the private-file cleanup worker source as
well as the API** so staged upload references are recognized. Keep the live runtime,
scanner, private-storage policy, jobs/applications, backups and baseline checks intact.
No production activation is included in this preparation. Direct bulk files can be
activated independently of configuring the optional Google import connection.

Verification: standard production check/test/lint/build run passed **684 backend
tests (8 existing skips), 699 frontend tests and all 387 asset references**. Local
browser acceptance selected a synthetic PDF and DOCX, detected the shared email,
showed the duplicate warning, then confirmed and imported exactly one synthetic
candidate while skipping the second. No real candidate files or production records
were imported. Final focused edge-case regression is recorded below.

Final focused bulk/sheet/Member regression: **49 passed** after missing-email correction, tampered-file rejection, frozen-confirmation, preview-deletion cleanup and permanent-resume preservation tests. Ruff and migration consistency checks pass.


## Compact importer presentation — prepared follow-up

The importer uses a smaller two-card start page for file uploads and Google Sheets,
with Google-access help in a disclosure. Compact controls and chevrons, a single
summary strip, tighter preview rows, collapsible source-column mapping and a bounded
recent-history list reduce vertical space. The methods stack below 760px; table
scrolling stays inside the preview. Theme colors and keyboard focus remain supported.
All form actions, field IDs, upload limits, permissions, explicit confirmation,
duplicate checks and no-email behavior are unchanged. Existing importer/upload/Member
regression tests: 49 passed. Desktop browser verified both the start and preview
layouts and the column-mapping disclosure. No production deployment occurred.


## Resume-only document screening — prepared follow-up

Both uploaded and Drive-linked files now pass the same bounded local screening
before candidate creation. The accepted formats remain PDF/DOCX, with signature,
structure, size, timeout/resource limits and malware scanning. DOCX package types,
macro/binary payloads and embedded attachments are checked; ordinary printer-setting
metadata is permitted. PDF forms, script/action payloads and embedded attachments
are rejected. Valid resume hyperlinks are retained.

Readable text must contain a plausible candidate name and resume section evidence
(skills, experience, education, projects or certifications), plus contact information
or additional section evidence. Ordinary invoice/letter samples and blank documents
are rejected before any profile write. This is conservative screening, not a proof
of document intent: real resumes in unsupported layouts/languages or image-only scans
may be rejected, and an unrelated document deliberately made to look like a CV can
still evade semantic screening. Human review/confirmation therefore remains required.
No AI/external classifier or email is used, and existing profiles/applications remain
unchanged. Newly detected details never overwrite the submitted sheet answers.

Focused importer/upload/Member suite: 54 passed, including unrelated PDF/DOCX,
blank-file and embedded-payload rejection. Full backend verification recorded below.

Final full backend regression for resume-only screening: **694 passed, 8 existing skips**. Ruff, manifest verification and local UI wording verification passed. Production remains unchanged; live deployment is still pending.


## Natural career layouts and complete field mapping — prepared fix

The original compact detector required literal Company:/Role: labels and missed
ordinary dated employment headings and summary phrases such as “with 6 years building”.
The bounded child now reuses the canonical deterministic career parser for current
employment and dated experience, and reads explicit summary totals. No AI/provider,
network or worker parsing side effects are introduced. Education stops before later
achievements/awards. Explicit header country/city values and profile links without a
URL scheme are supported; college/job locations are not substituted for current city.

New optional reviewed fields include current location, education, GitHub and
professional summary; these persist to CandidateProfile as well as import receipts.
Old saved mappings remain confirmable without needing an extra confirmation click.
Compensation and notice period remain blank when not stated in the source.

The reported local imported record was repaired by filling missing career/location/
education/summary/LinkedIn/experience fields from its unchanged original resume only.
Its identity, existing nonblank values, other profiles and all application rows were
preserved, and the correction was logged. No real resume content or personal identity
was added to Git. No emails or production mutations occurred.

Validation: 56 focused importer/upload/Member tests; full backend **696 passed,
8 existing skips**; Ruff, manifest and Django checks passed. Synthetic natural-layout
regression covers dated jobs without colon labels, a self-declared total, explicit
location, scheme-less LinkedIn, education boundaries and final field persistence.
Browser verified the corrected local Candidates row. Live deployment remains pending.

Private Google setup preparation: the local launcher now honors an explicitly configured importer credential path instead of unconditionally clearing it. No credential has been provisioned yet. Google Cloud account verification is required to continue setup; no sharing permissions, production configuration or business records were changed during this preparation.


## Verified live activation

The live importer and separate private Google connection are active on Mumbai. All existing profile/application fingerprints and 54 original jobs passed preservation checks. Google Sheet reads passed from the API container. Of the 822 linked resumes checked at setup, 12 were already readable; 810 require their owners to grant access. No sharing requests, sharing notifications, import POSTs or emails were sent. The first rollout stopped safely on a Docker mount-representation check before migrations or traffic changes; its corrected controller and all evidence are retained. Public receipts are in `../history/enter-candidate-import-20261221-r1/`.
