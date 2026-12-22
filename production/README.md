# Authoritative production source

GitHub `main` and `production/source/` are the source of future production releases. This tree contains the merged release deployed on 7 December 2026, including all 48 reviewed jobs and the newer candidate website features. The root development tree and its branch history are retained for ongoing/local work; production Dockerfiles ship only this canonical tree.

For a production request, edit `production/source/frontend/` or `production/source/backend/`. Preserve both the restored job/page behavior and the newer candidate flows. The normal production build fails when source differs from the reviewed manifest. After an authorized change, review the diff, run the affected tests, intentionally update any job contract, then record its task/PR reference:

```sh
python3 production/check_source.py --record-reviewed TASK_OR_PR_REFERENCE
make production-check
cd production/source/frontend && npm ci && cd ../../..
DATABASE_URL=postgresql://enter:enter@127.0.0.1:5433/enter_release_test make production-verify
```

The default backend suite here is the 225-test production suite; the complete older development test collection remains in the root development tree and Git history. The frontend suite contains all 670 tests without exclusions. Tests use synthetic providers/email and a disposable local PostgreSQL database.

Build from the repository root with `frontend/Dockerfile` and `backend/Dockerfile.production`. Both use this source tree and fail its manifest check. The runtime image IDs are pinned to the deployed release, preserving its dependency, proxy, security and legal configuration. Build on the approved builder where those images are already present. Changing a runtime/dependency base requires separate review and matching acceptance checks. Never copy a saved index.html or reuse an older frozen package as the production source.

No command here activates a release. Before an explicitly approved activation, acquire the exclusive deployment lock, run `make production-drift`, verify fresh backup/readback/isolated restore, and recheck drift immediately before replacing services. Preserve the live Compose configuration and change only reviewed image references. Do not use the historical generic Compose examples to replace the active stack. Preserve the rollback images/configuration, existing data, held notifications and email history; never replay mail or reverse data-bearing migrations.

`live-baseline.json` pins the current images, all public files, backend source, job catalog, Compose hash and backup verifier. A drift mismatch means stop and reconcile, not overwrite or silently reset the baseline. After a verified deployment, record its new baseline and source commit in this directory as part of the next source update. The backup database limit is now 100 MiB; the 50 MiB archive cap and 1280 MiB available-memory check remain in force.

The original merged source archive and rollback evidence are retained under `/var/lib/enter-merged-opportunities-20261207-r5/`. The latest admin resume release evidence is under `/var/lib/enter-career-resumes-20261207-r2/`; the current-source pointer is `/var/lib/enter-merged-opportunities-current.json`. The checked-in baseline has only hashes and public job data. SSH keys, secrets, resumes, private backups, built assets and node_modules must never be committed.

Career applications keeps **View resume** and **Download resume** inside each application detail page, with no separate Resume list column. PDFs open privately in the browser; DOCX files have an escaped text preview and an original-file download. Existing `view_careerapplication` and `download_career_resume` permissions still apply. Preview/download responses are private and are audited without storing resume contents in logs.

All candidates shows resume View and Download actions at the top of individual profiles, above Identity and contact, with no additional list column. Existing resume authorization, scan, processing, active-account, deletion and recovery checks remain enforced. Latest candidate-profile release evidence: `/var/lib/enter-admin-ctc-labels-20261208-r1/`. The duplicate Candidate resumes row is omitted from Related records.

The Talent Network confirmation form omits the role input, keeps phone and work preferences together, and submits an explicit network-path flag without changing saved career preferences. Latest release evidence: `/var/lib/enter-talent-network-form-20261208-r2/`.

Before browser acceptance, wait for backend readiness and confirm the public Google sign-in configuration is enabled.

The Talent Network desktop confirmation card is narrower, with tighter card spacing and a compact resume summary. Mobile controls remain unchanged. Release evidence: `/var/lib/enter-talent-network-compact-20261208-r2/`. Production verification used isolated synthetic PDF and DOCX uploads through HTTPS, the real scanner and processing worker, and checksum-matched downloads; test accounts/files were removed. File-picker and drag-and-drop frontend tests pass.

Candidate profiles show the saved answer to “What is the most meaningful thing you've built? (optional)” in an expanded Candidate's answer section near the top. Existing private-career-answer permissions still apply; blank answers are labelled Not provided (optional), and no duplicate/list column is added. Release evidence: `/var/lib/enter-admin-meaningful-work-20261208-r1/`.

Candidate resume actions show the latest authorized available resume by default, including its filename. Older authorized versions are retained in a closed Older resumes disclosure with their View and Download links. No resumes are deleted and existing access/scan checks remain enforced. Release evidence: `/var/lib/enter-admin-resume-history-20261208-r2/`.

The admin resume section uses compact file rows with upload dates, aligned View/Download actions and responsive layout in light and dark themes. Latest resume remains visible and history starts collapsed. UI refinement evidence: `/var/lib/enter-admin-resume-clean-20261208-r2/`.

Candidate admin profiles prioritize submitted contact details, experience, compensation, work preferences, filled optional details and permission-scoped career answers. Lists use the candidate-entered email; blank optional rows and raw JSON are omitted from the main profile. System/consent records remain in a collapsed section. Required zero values are retained. Resume history and permission checks are preserved. Release evidence: `/var/lib/enter-admin-profile-clean-20261208-r1/`.

Candidate profiles omit the Work history section; stored work-experience records are retained. Release evidence: `/var/lib/enter-admin-no-work-history-20261208-r1/`.

Candidate list filters: Skills (comma-separated, all required), inclusive minimum/maximum total experience, and Clear. Whole-word matching distinguishes Java from JavaScript. Existing list search, status, ordering and pagination are retained. Deployed with passing drift and backup/restore checks; evidence: `/var/lib/enter-admin-candidate-filters-20261209-r1/`.

## Application locations — 9 December 2026

The application and Talent Network confirmation forms require at least one candidate-selected location, support multiple selections and Other city entry. The admin candidate list and detail page show only `career_preferences.preferred_locations` as Location, without a resume-location fallback or duplicate preference row. Blank legacy selections display Not provided; resume extraction data is retained without being displayed as the application location. Server-side profile submission and job application validation enforce a saved selection. All 48 jobs and newer candidate/admin features are preserved.

Release `enter-application-locations-20261209-r1` passed 671 frontend tests, 227 backend tests, lint, the production build, asset checks, repeated live drift checks and off-host backup/isolated restore verification.

Follow-up release `enter-application-locations-compact-20261209-r2` uses a compact two-column floating location menu with application typography and green checkboxes. The menu is rendered outside card clipping, stays anchored on scroll/resize, and flips above when needed; opening it does not move the form. All 671 frontend tests, lint, build and live checks passed; backend and data are unchanged.

Follow-up release `enter-application-location-inline-20261209-r3` keeps custom city entry inside the floating location menu, without a separate Other field or comma help text. Required multi-location validation remains. All 671 frontend tests, lint, build, live UI, drift and backup/restore checks passed; all 48 jobs and newer changes are preserved.

Release `enter-application-location-contained-20261209-r4` bounds the location menu to the application card and viewport. It opens above the trigger when space below is insufficient, and scrolls internally if needed. Menu width includes padding and borders, preventing horizontal overflow. Required selections and inline custom entry remain unchanged. Validation: 671 frontend tests, lint and build; local card containment verified.

## Explicit spreadsheet resume sharing — 9 December 2026

Release `enter-shared-resumes-20261209-r1` adds individual 256-bit bearer grants for the explicitly approved spreadsheet resumes. `/api/v1/shared-resumes/<token>/` streams an inline PDF; `?download=1` downloads the original. Only token hashes are stored; grants can be revoked with `revoked_at`. Source replacement, deletion, disabled accounts, unsafe scan/processing state, identity issues and recovery quarantine deny access. Existing admin authentication is unchanged. The seven DOCX sources have separately generated PDF previews. No tokens or resume files belong in Git. Migration 0066 is additive and must remain during rollback. Backend regression suite: 234 passed.

Release `enter-remove-recruiter-nav-20261209-r1` removes For Recruiters from the public desktop and mobile landing navigation. Recruiter routes and existing authentication remain intact. Frontend tests, lint and production build passed.

Release `enter-location-below-20261209-r1` replaces the floating location portal with a compact in-flow menu below the trigger. The card expands to contain it, preserving required multiple selections and inline Other entry without covering fields above.

Release `enter-submission-consent-20261209-r1` also fixes canonical frontend builds missing the approved legal-content flag. Vite production builds now enforce the same approved consent and candidate-only settings as the production Dockerfile. The live form loads the current published submission text/version; backend acceptance validation remains unchanged. All 671 frontend tests, lint, build and asset checks passed. Live isolated synthetic verification rejected missing versions (400), accepted the current version (200), and rolled back its records without email. Both releases passed drift, backup/restore and 48-job catalog checks.

Release `enter-location-picker-20261209-r1` replaces the expanding location menu with a compact centered modal picker. The underlying form keeps its height and position; multiple locations, inline Other entry, required validation, Escape/Done dismissal and keyboard focus containment are preserved. Canonical production consent settings remain enforced. Validation: 671 frontend tests, lint, production build and local visual check.

Release `enter-location-no-scroll-20261209-r1` changes only the location selector presentation: its full options open below the field in normal form flow, with no internal scrolling, upward flip, modal or card overflow. The card expands to contain the options. Selection, Other entry and submission behavior remain unchanged. All 671 frontend tests, lint and production build passed.

Release `enter-location-scroll-final-20261209-r1` follows the latest request: restore internal scrolling and a downward-only dropdown bounded by the card and viewport. The form no longer expands. This change is limited to location-menu presentation; submission and all newer features remain intact. Validation: 671 frontend tests, lint and production build passed.

Release `enter-admin-candidate-sheet-20261209-r1` makes All candidates a compact, horizontally scrollable spreadsheet-style list containing candidate contact, career, compensation, preferences and application details. Clicking a name opens a resume-only dialog with the latest authorized resume and collapsed older versions; View and Download retain existing permissions, scan, identity and account checks. Private career answers remain permission-scoped. Search, skills/experience filters, ordering and pagination are preserved. No candidate records or public frontend assets are changed. Validation: 236 backend tests, focused final regression, lint and synthetic browser verification.

Final refinement `enter-admin-candidate-sheet-20261209-r2` groups email, telephone, LinkedIn and available GitHub links into one Profiles icon column. Only saved contacts are shown; links have accessible labels and exact-value tooltips. Long cells scroll internally within compact rows without discarding content. Candidate names still open the resume-only dialog. Final focused regression: 23 passed; long synthetic text stayed within a 77px row in browser verification.

Release `enter-admin-sleek-20261209-r1` tightens only candidate-list presentation: 49px maximum rows instead of 77px, smaller theme-aware profile icons, quieter dividers, title-case headers, compact filters and a narrower resume dialog. Full cell content, links, filters and permissions are retained. Focused tests: 20 passed; synthetic browser layout verified.

Release `enter-admin-business-filters-20261209-r1` replaces technical sidebar filters with College, Notice period, candidate-selected Location, Roles, Experience and CTC. Roles match designation, desired role and applied catalog titles; CTC supports current/expected inclusive ranges; notice supports immediate and maximum-day bands. Existing skills search, pagination and permissions remain. Filter forms preserve one another's values. Invalid ranges fail closed. Focused regression: 23 passed; compact panel visually verified.

Release `enter-mobile-resume-20261209-r1` hardens mobile CV selection: read PDF/DOCX bytes before the CSRF/network wait, upload an independent in-memory file, and clear picker inputs only after completion. Unreadable device/provider files get explicit save-and-reselect guidance. No automatic POST retries or changes to permissions, scanning, application validation or candidate records. Validation: 674 frontend tests, lint and build; isolated production PDF/DOCX upload, scanning, processing and checksum-matched downloads passed before activation. The reported Android browser failure could not be reproduced on the original device, so candidate retry remains the final device-specific confirmation.

Release `enter-engineering-subcategories-20261209-r1` changes only opportunity subcategory presentation: Engineering labels omit the Engineer suffix and use SDET/QA; the other five tracks show no subcategory row. Internal classification, job titles, catalog records and filtering semantics are retained. Validation: 26 opportunity tests, TypeScript/production build and local browser checks across all six tracks.

Release `enter-combined-subcategory-20261209-r1` combines Frontend and Mobile into one Frontend/Mobile button with OR matching across the existing two classifications. All other controls remain unchanged. Validation: 26 opportunity tests, TypeScript/production build and local browser results include both frontend and mobile listings.

Release `enter-admin-skills-drawer-20261209-r2` moves Skills into the existing Candidate filters drawer and removes the duplicate skills/experience toolbar above the table. Search, skill matching, ranges, existing filters and candidate data are unchanged. Focused regression: 9 passed, including combined skills/experience/business filters and no duplicate field in the drawer.

## Resume column quality — 9 December 2026

Release `enter-resume-column-quality-20261209-r1` validates rules, AI and cached extraction at the shared profile-persistence boundary. It rejects contact/project links in Skills and Education, obvious work prose mixed into Education, and work-mode or department placeholders in Current company. Rejected proposals remain in private resume metadata for review; raw evidence and candidate-entered fields are preserved. Unknown values are not inferred. This reduces known extraction failures; arbitrary resume layouts can still require review.

The backend and the durable resume worker both received the minimal patch, using their respective existing image bases. The production drift baseline now includes the resume worker image and source hashes. Backup/readback/isolated restore passed before activation. Validation: 252 canonical backend tests and 20 upload/worker regression tests. All 48 jobs and frontend files remain unchanged. The earlier data cleanup is durable database history and is not replayed by deployments.

Post-deployment synthetic PDF and DOCX uploads through public HTTPS both passed scanning, processing, column-quality assertions, original-file download checksum checks and invalid-file rejection. Both synthetic accounts and all four test files were removed; existing candidate data was not modified by these checks.

## Google Analytics and Website Analytics — 9 December 2026

Release `enter-ga4-20261209-r1` activates consent-gated GA4 tracking with the verified new property 568567986 / measurement G-PJ40XFLG60 and the compact superuser-only Website Analytics dashboard. Reports use the existing Analytics reader service account through AWS Workload Identity Federation, restricted to the existing EC2 role; no private keys are used. Candidate identity, resume contents, private route values, query strings and form fields are excluded from telemetry. Existing Google OAuth is unchanged.

The release was reconciled with the concurrent resume-column-quality release and preserves its worker image/source baseline. Validation: 678 frontend tests, 259 backend tests, lint, TypeScript, production frontend build, built-asset checks, 48-job contract, non-root candidate-image live reports, repeated drift gates, fresh encrypted off-host backup/readback/isolated restore and production live report checks. An initial activation verification command missed DJANGO_SETTINGS_MODULE and automatically rolled back; the corrected verification then passed on the final activation. Existing workers, scanner, database and edge identities/start times were unchanged by the final activation.

Evidence and rollback configuration are under `/var/lib/enter-ga4-20261209-r1/`; the current-source pointer and reviewed live baseline record the deployed source revision. Only the backend/frontend image references, two Analytics backend environment values and its read-only external-account configuration mount were changed. The frontend proxy routing is unchanged apart from the narrow Analytics CSP additions. See `production/analytics/README.md` for count definitions and remaining historical-coverage limits.

## Compact candidate filters — 2026-12-09

Release `enter-compact-candidate-filters-20261209-r1` adds All candidates / Draft /
Submitted to the compact candidate filter drawer. Existing skills, college, notice,
location, roles, experience and CTC filters remain available. Only the filter module
and changelist template were overlaid on the live GA4 backend; the frontend,
resume worker, Analytics configuration and all 48 stable jobs were preserved.

Validation: 260 backend tests, affected-file lint, production source/restoration
checks, local and live visual verification, fresh encrypted backup/readback/isolated
restore, final locked pre-activation drift and post-activation drift passed.
Read-only live status filtering matched database counts: 1485 all, 200 Draft,
1285 Submitted at verification time. Evidence and rollback configuration:
`/var/lib/enter-compact-candidate-filters-20261209-r1/`.

## Candidate admin columns — 2026-12-09

Release `enter-admin-columns-20261209-r1` removes Industry, Company type,
Employment type, Job the candidate is looking for, Summary and Build lead
preference from candidate spreadsheet lists. Work preferences appears only under
Opportunities not listed. Candidate-selected application locations remain the
Location source; missing selections are not replaced with resume guesses.
Only `talent/admin_workspace.py` changed in the runtime image. No data migrations
or candidate writes were performed. Frontend, Analytics, all 48 jobs and workers
were preserved. Validation: 264 backend tests, lint, source checks, fresh encrypted
backup/readback/isolated restore, locked pre-activation drift and post-activation
drift passed. Live read-only verification matched all 1485 candidates (200 draft,
1285 submitted), both application paths and every saved location display.
Evidence/rollback: `/var/lib/enter-admin-columns-20261209-r1/`.

## Automatic analytics popup — 2026-12-09

Release `enter-no-analytics-popup-20261209-r1` changes only the initial open state
of AnalyticsConsent to false. The preferences control remains available; saved
consent, Allow/Decline actions, analytics tracking and dashboard are unchanged.
Validation: 678 existing frontend tests plus 3 consent regression cases, lint,
build and asset checks passed. Locked drift, fresh encrypted backup/readback/
isolated restore and post-deployment drift passed. Live visual verification
confirmed the popup was absent and the existing granted choice still showed On.
Backend, workers, candidate data and all 48 stable jobs were preserved.
Evidence/rollback: `/var/lib/enter-no-analytics-popup-20261209-r1/`.

## Floating analytics control — 2026-12-09

Release `enter-no-analytics-control-20261209-r1` removes AnalyticsConsent's rendered
UI only. Its page-view lifecycle remains active; analytics.ts, stored consent
choices, Analytics dashboard, backend and candidate data are unchanged.
Six focused analytics/consent tests, lint, build and asset checks passed.
Locked pre-activation drift, fresh encrypted backup/readback/isolated restore,
post-deployment drift and live UI verification passed. All 48 jobs and workers
are preserved. Evidence: `/var/lib/enter-no-analytics-control-20261209-r1/`.


## Candidate resume columns — 2026-12-09

Release `enter-admin-resume-columns-20261209-r1` removes Candidate preferences
from candidate lists, places saved strongest skills first without discarding other
skills, and supplies conservative education/current employer/designation display
fallbacks from the latest clean completed resume. Candidate-edited, pending,
rejected, ambiguous and identity-blocked proposals are excluded. Saved profile
values are not overwritten. Job applied for remains based on actual applications;
missing applications display No application yet. No candidate records were written.

Validation: 277 backend tests, final focused regression and lint, source contract,
locked drift, encrypted off-host backup/readback/isolated restore and live admin
verification passed. Live verification found all 1488 candidates (198 draft,
1290 submitted), with supported display recovery for 37 education, 6 employer
and 6 designation values. Unknown values remain Not provided. All 48 stable jobs,
public assets, analytics and other service images were preserved. Evidence and
rollback: `/var/lib/enter-admin-resume-columns-20261209-r1/`.

## Candidate filter panel — 9 December 2026

Release `enter-filter-drawer-20261209-r3` changes only candidate filtering presentation: compact right-side panel beside the desktop spreadsheet, mobile drawer, Draft/Submitted status, skill chips, applied-filter removal/counts, visible College / University and validated ranges. Current CTC is the default; existing expected-CTC URLs remain supported. Candidate records, existing matching semantics, analytics, public frontend and all 48 job IDs are preserved.

Validation: 313 backend tests, local light/dark/mobile workflow, production-mode static manifest and candidate page rendering, fresh encrypted backup/readback/isolated restore and repeated drift checks. Deployment evidence and rollback configuration: `/var/lib/enter-filter-drawer-20261209-r3/`. The first activation was rolled back after a missing static manifest entry was detected; the final build runs collectstatic and verifies manifest URLs and page rendering before activation. Every future release introducing Admin static files must do the same production-mode asset checks.

Release `enter-slim-filter-20261209-r1` changes only candidate_filters.css: a 300px filter panel, tighter spacing, quieter headings and smaller controls. Existing filters, candidate data and unrelated pages are unchanged. Local light/dark/mobile filtering checks, production static manifest/render checks, backup/readback/isolated restore and post-activation drift passed. Evidence: `/var/lib/enter-slim-filter-20261209-r1/`.

Release `enter-align-filter-20261209-r1` changes only candidate_filters.js to align the desktop filter panel with the candidate table, including a second positioning pass after the table moves aside. Mobile positioning and filtering semantics are preserved. Local workflow checks, production rendering, live fingerprinted asset verification, fresh encrypted backup/readback/isolated restore and post-activation drift passed. Read-only verification found all 1522 candidates (213 draft, 1309 submitted). All 48 stable jobs and unrelated services remain unchanged. Evidence: `/var/lib/enter-align-filter-20261209-r1/`.

Release `enter-search-filter-20261209-r3` changes only candidate-list search/filter presentation: one compact toolbar, rounded icon search, no duplicate footer total, autocomplete disabled on search/filter controls, and a stationary Filters button while the sheet narrows beside the panel. Existing filtering, pagination, candidate records and all 48 jobs are preserved. Validation: 313 backend tests, 686 frontend tests, lint/build/assets, locked drift checks, fresh encrypted off-host backup/readback/isolated restore, live search/status filtering and exact button-position checks. Evidence: `/var/lib/enter-search-filter-20261209-r3/`. The first activation rolled back on generated asset hashes; the final check verifies those copies against the reviewed CSS/JS source.

Release `enter-github-logo-20261209-r1` replaces only the GH text in candidate profile links with ENTER's existing GitHub SVG. URLs, permissions, search/filter behavior, candidate records, public assets and all 48 jobs are preserved. Validation: 313 backend tests, live SVG rendering, read-only candidate/filter checks, locked drift, fresh encrypted off-host backup/readback/isolated restore and post-activation drift passed. Evidence and rollback: `/var/lib/enter-github-logo-20261209-r1/`.

## Admin review sheet — 11 December 2026

User-approved release `enter-admin-sheet-20261211-r1` shows up to 500 rows on All
candidates and Career applications. Names open the latest authorized resume in a
new tab; PDF viewer downloads and DOCX original downloads retain existing checks.
Missing candidate values are blank. Phone icons expose a copy action. Comments,
reason for change and screening status are editable with normal staff change
permissions and admin history. Compact controls have consistent dropdown arrows
and no textarea resize grips. Header filters preserve other active criteria;
profile-status visibility and filtering are restricted to superusers. Careers
submissions serialize duplicate identity/job checks before storage or notification;
listed opportunity applications retain their existing uniqueness constraint.

Migration 0067 adds review fields with database defaults so the previous backend
and existing worker remain compatible during rollback. Retain these additive
columns during rollback. No accounts, permissions, candidate answers, resume
contents, job IDs, frontend image, workers or notification settings are changed.
The canonical source also records the already-deployed current-company frontend
r3 and reconciles the documented worker memory/no-swap setting and backup verifier;
those runtime changes are preserved, not reactivated by this release.

Validation: all 327 canonical backend tests, 688 frontend tests, frontend lint,
canonical production build/assets and changed-file Ruff checks passed. Build the
standard canonical backend Dockerfile on the approved builder; it preserves the
exact active runtime/dependency fingerprint and runs collectstatic so new admin
assets are present in the production static manifest.
Fresh backup/readback/isolated restore, locked drift, production-mode rendering
and post-activation checks are required before recording deployment completion.

Deployment completed as `enter-admin-sheet-20261211-r1` from source revision
`b647e3fc48f5ac279887db6180a4f84482d96125`. Evidence and rollback configuration:
`/var/lib/enter-admin-sheet-20261211-r1-attempt2/`. The first attempt stopped
before schema/service activation because the network-disabled standard build tried
to reinstall an existing dependency. The successful packaging inherits the exact
active runtime and verifies unchanged package and startup-setting fingerprints.
Fresh encrypted off-host backup/readback/isolated restore, the additive migration,
production static manifest, 500-row rendering, role restrictions, health, Google
configuration and final drift all passed. Live read-only verification covered
2515 candidates and 55 career applications. All 48 job records, frontend file
hashes, worker images and unrelated service IDs/start times were preserved.

## Admin and workspace release — 11 December 2026

Deployed `enter-admin-workspace-20261211-r1` from canonical source commit
`fedfe81247a9734a990f0cf51bbd9e860f0c0b3d` after explicit user approval.
Evidence, fresh backup/restore verification and rollback configuration are retained
under `/var/lib/enter-admin-workspace-20261211-r1/`.
Superadmins use `/admin/`; Admins and Members use `/workspace/candidates/` with the
same underlying permission checks. The release includes the approved spreadsheet,
team management, section access, submitted-only staff views and neutral admin UI.
Only the backend image and the public gateway's workspace route changed; the
frontend image/files, 48 job records and other service identities were preserved.
The gateway was validated and reloaded using SIGUSR1 without replacing its container.
Additive migrations 0070–0072 passed. Existing user accounts were not reassigned.
Production verification passed: 384 backend tests, 688 frontend tests, lint/build,
asset checks, fresh encrypted backup/readback/isolated restore, private read-only
500-row rendering and role checks, health and workspace login routing. Live render
checks covered 2536 candidates and 55 career applications. The checked-in baseline
also pins the gateway file hash for subsequent drift checks.

## Admin loading performance — 11 December 2026

Deployed `enter-admin-speed-20261211-r1` from canonical source revision
`07d7fcabbbaa4de999eba21aa2d617d5ea296425` after explicit approval.
Only fixed resume-heading regex compilation and the complete-saved-column fast
path changed, with two performance regression tests. No UI, permission, schema,
frontend, gateway or dependency changes. In a single read-only live snapshot,
500-row rendering improved from 11.38s to 1.951s with identical HTML except for
rotating CSRF tokens. Canonical verification passed 386 backend tests, 688 frontend
tests, lint/build/assets, backup/readback/isolated restore and production role,
workspace, health and fingerprint checks. Evidence and rollback configuration:
`/var/lib/enter-admin-speed-20261211-r1/`. Public files, all 48 jobs and unrelated
service identities/start times were preserved.

## Company admin removal and candidate login menu — 11 December 2026

Deployed `enter-admin-menu-20261211-r1` from canonical source commit
`b95cdc43a13dffddfa041692bf9dee36238ca720` at the user's explicit request.
Company Enquiries is omitted from all admin/workspace navigation and team section
choices; authenticated direct admin/workspace access is denied. Stored enquiries
and public enquiry submission remain unchanged. The desktop/mobile For Candidates
menu now lists Opportunities followed by Log in at `/candidate/login`.
The standard canonical frontend and backend Dockerfiles were used; the frontend
matched all locally verified build hashes and retained the exact existing proxy,
security and runtime configuration. No schema or gateway changes occurred.
Validation: 387 backend tests, 689 frontend tests, lint/build/assets, fresh encrypted
backup/readback/isolated restore, live sheet/role checks, Company Enquiries denial,
health and browser menu verification. All 48 job records and unrelated service
identities/start times were preserved. Evidence and rollback configuration:
`/var/lib/enter-admin-menu-20261211-r1/`.

## Company Enquiries retained with hidden contents — 11 December 2026

The user clarified that Company Enquiries should remain visible with an empty
page and all stored records preserved. Deployed `enter-company-empty-20261211-r1`
from source commit `27b51cd2416bb1e4a30a8980c8eb080405d45180` to implement that
confirmed behavior. Navigation and section access choices are restored, while
HiringEnquiry admin querysets return no rows (including direct detail/attachment
lookups). Employee Layoff Support querysets retain their existing behavior.
No records, attachments, permissions, schema, public enquiry submission or gateway
settings were changed. The candidate Log in menu from the previous release stays
live with the exact same frontend image/files. Validation: 387 backend tests,
689 frontend tests, lint/build/assets, live empty-section and browser checks,
backup/readback/isolated restore, health, roles and fingerprints. All 48 jobs and
unrelated service identities/start times are unchanged. Evidence and rollback:
`/var/lib/enter-company-empty-20261211-r1/`.

## Enquiry filters and email copying — 11 December 2026

Deployed `enter-email-copy-20261211-r1` from canonical source revision
`be025b0af4d1fc5b19f7f0842dee97a8d7af8783`. Company Enquiries and Employee
Layoff Support omit list filters and their toggle/panel. Candidates and Career
applications retain their filters. All four lists support email hover/focus Copy
controls and Copy all emails. Bulk copying uses the existing permission-scoped
ChangeList queryset, respects search/filters, ignores pagination, excludes blanks
and deduplicates addresses. It is GET-only, private/no-store and never changes
records. Company Enquiries retains its empty queryset, so stored hidden addresses
cannot be copied. New controls reattach after spreadsheet contact edits.
Validation: 391 backend tests, 689 frontend tests, lint, canonical build/assets,
local clipboard checks, live four-model copy/role/filter checks, production clipboard
verification, fresh encrypted backup/readback/isolated restore, health and drift.
No schema, public website, gateway or existing permission changes; all 48 jobs and
unrelated service identities/start times are preserved. Evidence and rollback:
`/var/lib/enter-email-copy-20261211-r1/`.

## Admin control removals — 14 December 2026

Deployed `enter-admin-controls-20261214-r1` from canonical source commit
`1a5a2f27bb9157d09bdf56039c5c9c45a429b194` after explicit user approval and the
user restored SSH access. Only two UI controls changed: Copy all emails is no
longer created on the four lists, and Candidates/Career applications no longer
load the column-filter script or show header filter icons/popups. Individual
email/phone copying, main Filters controls, sorting, editing, permissions and data
are unchanged. No server access rules were changed by this deployment.
Validation: 18 focused tests, 391 backend tests, 689 frontend tests, lint/build/assets,
fresh encrypted backup/readback/isolated restore, production render/role/static
checks, browser checks on both sheets, health and final fingerprints. No schema,
public website, gateway or background-service changes; all 48 jobs are preserved.
Evidence and rollback configuration: `/var/lib/enter-admin-controls-20261214-r1/`.

## Candidate-only role navigation — 14 December 2026

Deployed `enter-candidate-roles-20261214-r1` from canonical source revision
`2001ba177602705d611755293220e1640d005031` after explicit approval of the final
Candidates-only layout. Candidates has six centred role-category pills; only
Engineering expands into its eight reference subroles. Category/subrole filters
use saved designations, selected network roles and applied public job titles,
combine with existing filters/search, preserve query state and reset pagination.
Invalid combinations fail closed; existing submitted-only and section checks remain.
The search is 400px wide and centred, with the result count beside it. It supports
saved role, skills and candidate-selected location searches. Candidates no longer
shows the Edit cell/Copy toolbar buttons; keyboard cell editing and copying remain.
Career applications has no role pills, no altered search layout and retains its
existing toolbar controls. No schema, public website, gateway, permissions or
background services changed; all 48 public jobs and stored records are preserved.
Validation: 408 backend tests, 689 frontend tests, lint/build/assets, local keyboard
editing, live 400px/centering geometry, Engineering/AI and Career UI checks,
production role/render/static checks, fresh encrypted backup/readback/isolated
restore, health and fingerprint checks. Evidence and rollback configuration:
`/var/lib/enter-candidate-roles-20261214-r1/`.


### Required application details and control polish — 14 December 2026

Deployed `enter-application-details-20261214-r1` from canonical source revision
`9508ab6c21670dd995f1f60c101b202c737e281e` after explicit production approval.
Talent-network/opportunity confirmation requires current company and one current
city, without replacing historical preferred-work-location data. Careers now saves
required current company, one current city, total experience and notice period;
all visible Careers application fields are required. Zero experience/CTC and
immediate availability remain valid. Existing applications are preserved by the
four-field additive migration, with database defaults/nullability retaining rollback
compatibility. Saved Careers details display and edit on their own application row.
Public application numeric spinners are hidden, dropdown chevrons are compact and
inset, and form/salary autocomplete is disabled. Remaining Edit cell/Copy toolbar
buttons are removed; keyboard editing and individual contact copying remain.
Permissions, job catalog, gateway, worker, unrelated services and existing data are
unchanged. Validation: 427 backend tests, 688 frontend tests, lint, production build
and asset checks; migration/default checks; read-only live admin/render/role checks;
fresh backup/readback/isolated restore; health, exact source/image checks and
post-deployment drift. The live Careers form was visually verified without submitting
an application or sending email. Evidence and rollback configuration:
`/var/lib/enter-application-details-20261214-r1/`.


### Enquiry count spelling — 14 December 2026

Deployed `enter-enquiry-plural-20261214-r1` from canonical source revision
`c5053333d90c3650ce013d465bc27ee350b96893`. Only the model plural labels change:
“hiring enquiries” and “employee transition enquiries”. Migration 0074 records
model display options only; no data/table schema or permissions are changed.
427 backend tests, 688 frontend tests, lint/build/assets, exact live render/spelling,
backup/readback/isolated restore, readiness and post-activation drift passed.
The first attempt stopped before activation because free disk was below the
unchanged 5 GiB backup gate. Two confirmed unused intermediate build stages from
the prior release were removed; runtime/rollback images and all data were preserved.
Successful evidence: `/var/lib/enter-enquiry-plural-20261214-r1-attempt2/`.
Frontend, worker, catalog and unrelated services remain unchanged.


## Job-alert startup cache — 15 December 2026

Release `enter-job-alert-health-cache-20261215-r1` changes only the job-alert worker to image `sha256:8b202812299f94ea74a4b6d5170524939e39dd08b862464ee33c64dfcb79395c`. Its 326 application-source hashes match the retained base/rollback image `sha256:5549ed077074e9a6426ddc90ddb7598682dd6b2f53c0d6f9a8d4825dff8df32f`. The build-time hash-checked bytecode helper is from `7eb5284`; the replacement/rollback procedure is from `b8ac3fc`. All runtime environment values, mounts, health criteria, 10-second timeout and resource limits are preserved. No image build/transfer or new infrastructure was needed.

The verified encrypted backup/readback/isolated restore was reused within its existing two-hour freshness rule. Five-minute native baseline and six native post-replacement probes passed; median probe duration fell from 9.15 to 2.74 seconds, maximum accepted duration was 3.17 seconds, and observed job-worker CPU fell about 60%. See `job-alert-native-release.json`. Evidence: `/var/lib/enter-job-alert-controlled-20261215-r1/`.

API, frontend and resume-worker deployments, application source, migration history (through 0074), Gemini settings and historical resumes are unchanged. Hybrid extraction remains a separate, unactivated release. Preserve the existing application `source_revision` above; the added job-worker revision is component-specific. The live drift gate now also checks this worker's exact image, application hashes, limits and health configuration.

## Rules-only extraction complete — 16 December 2026

The final warm API handover is deployed and verified. Active API is
`enter-mumbai-test-backend-hybrid-warm-1`, image `8ec3d16eb403…`, application
source `794318d402733a12e225bb5f167f1c7bdd507201`, production binding `38303902`.
The same-container six native checks took 0.287–0.392 seconds; all 284 monitored
public requests succeeded. Genuine CEO-approved isolated recovery passed first.
Fresh independently owned Candidate and Career resumes completed scanning/async
processing and populated designation, skills and education in both production
Admin lists. See `rules-only-deployment-20261216.md` and its JSON evidence.

API and resume-worker rules flags are now true; every AI/paid/external-processing
switch remains false. Migrations 0075–0078, workers and frontend were not repeated
or replaced. Original API is retained healthy for rollback and existing backup/
SQL monitoring targets; preserve it. The live baseline now pins active/standby
roles and all eight new proxy routes. Earlier partial-deployment sections above
are historical. Existing resumes and 28 held notifications are untouched; no
historical reprocessing or Gemini activation is authorised by this release.


## Four approved opportunities — 16 December 2026

Published Lead HR, Founding Data Engineer, Data Engineer - II and Senior Machine Learning Engineer from source revision `2482558ca40e5668255fc6b679f755df03e1f238`. The catalog now has 52 jobs; the previous 48 records are unchanged. The active API changes only its catalog JSON, and the frontend retains the existing design with the four approved descriptions and route IDs. Resume extraction code, both workers, AI flags, all runtime settings, gateway and monitoring remain unchanged; no migrations or notification release occurred. All final production drift checks pass. See `four-opportunities-20261216.md` for validation and runtime evidence.

Follow-up `enter-four-jobs-20261216-r2` removes repeated description-body metadata from those four jobs and sets Data Engineer - II to **2+ Years / 25 LPA**. Source revision `2e8e5ba88f3253e8eefe8a60d359c8e63af9f135`; all 52 jobs and previous production features remain preserved. Final independent source/assets/catalog/worker/configuration checks pass.


## WFO wording and Lead HR experience — 16 December 2026

Release `enter-wfo-wording-20261216-r1`, source `718d70496f51229d17188ff8e05d8c8aa185f2c5`, uses **WFO** throughout published job work modes, including **WFO / Remote**. Lead HR is **42 LPA / Mumbai / WFO / 12+ Years**. All 52 stable job IDs, other job fields and UI are preserved. WFO aliases preserve existing on-site matching semantics. Workers, extraction code, Gemini switches, candidate data and notification ledgers remain unchanged; no notification scan/replay or migrations ran. Final independent live drift passes. See `wfo-wording-20261216.md`.

## Two approved opportunities — 16 December 2026

Release `enter-two-opportunities-20261216-r1`, source `f4a0f2b47843aaf52c407db0a72bf8a0bb972198`, adds Lead AI Engineer – Vertical AI Agents and Senior Product Manager. All previous 52 job objects are unchanged; the catalog now has 54 opportunities. Exact supplied descriptions and WFO formatting use the existing design. API catalog and fresh frontend assets alone changed; resume extraction, workers, AI/Gemini switches, migrations, candidate data and runtime configuration are preserved. Matching-email worker remains on its separate 48-job catalog; no matching email scan/replay or release of the 28 held historical notifications occurred. Independent final drift passed against the expected baseline retained before activation. Hybrid extraction work must start from this new baseline. See `two-opportunities-20261216.md`.

## Stage 1 API and resume service notice — 17 December 2026

Release `enter-stage1-api-notice-20261217-r3` publishes the reviewed API and frontend notice from application source `2ad6ff6cd6b15b605f2d64e0129848eb05d122f5`. The single approved attempt completed in 607.62 seconds, including fresh preflight, admission, bounded startup, frontend acceptance and public handover. Independent source/asset/catalog, routing, limits, health and monitoring checks passed before recording this baseline.

The API image is `sha256:d60a993de85ed63c12a016168e9e2d1845aa18469b56799805b237d8df6694a6`; the frontend image is `sha256:de9b06ca932034e7ba0bf4284a252a3443d4be37e5eb63e9bbbba49663721859`. All 54 jobs and 28 held notifications are preserved. Schema remains at `0081_resume_permission_rollback_compatibility`; migrations 0079–0081 were neither reapplied nor reversed. Gemini is disabled and its retained key remains unmounted. Both workers, candidate/manual data, privacy controls and budgets remain unchanged; no historical processing ran.

The frontend startup correction polls transient connection availability within the unchanged 120-second phase, then requires six consecutive exact index responses and all public file hashes. It passed in seven attempts / 12.29 seconds. The original warm API (`96b19088…`) and frontend (`da594d4c…`) remain running for exact rollback; the older catalog standby remains for backup/SQL monitoring. The eight-minute rollback reserve and all safety thresholds are unchanged.

Public non-secret release evidence and previous baseline are saved in `history/enter-stage1-api-notice-20261217-r3/`; complete CPU/traffic/health receipts are retained under `/var/lib/enter-stage1-notice-20261217-r3`. Successful native API/rollback and extraction evidence were reused without rebuilds or repeated migrations/tests. Worker-only Gemini activation, broader eligibility and historical Admin correction are separate later stages requiring approval.


## Independent warm job-alert health component — 18 December 2026

Release `enter-job-alert-warm-health-20261218-r1` changes only the job-alert worker command, health-test command and read-only canonical health helper. The validated cached AMD64 image remains `8b202812…`; matching mail catalog remains 48 jobs, public catalog 54. Full runtime-delta, six strict live probes and independent source/assets/configuration drift passed. API/frontend/resume worker, retained rollback services, monitoring, schema 0081, candidate/manual data, all 28 holds, privacy/budget controls and Gemini-disabled state are preserved. Stage 1 `6fb33522` remains the application release. No rebuild or migration ran. See `job-alert-warm-health-release-20261218.md` and JSON receipts. Stage 2 requires a fresh binding to this health component baseline and separate execution approval; prior tests and handover/extraction evidence remain reusable.

## Manual candidate-to-Member invitations — 20 December 2026

Release `enter-manual-onboarding-20261220-r3` deploys application source
`f0cd31b1347f34b5215a2912cae954d15c6ad82c` to the active API
`enter-mumbai-test-backend-manual-invitations-1`, image
`sha256:344d32c8735230f7dae13846bbc11b1495dc361f3d08275a7ba0cbc1e1e0ea05`.
The existing Add member form now accepts eligible existing candidate emails,
reuses their accounts without changing candidate profiles, names, usernames,
passwords or candidate roles, and defaults new Members to Candidates only.
Only an explicitly submitted successful invitation sends the branded HTML/plain
email. Existing active team members use Access/Edit; only Superadmins can
reinvite inactive Members. Deletion, recovery and privileged-identity guards
remain enforced, and delivery failure rolls back the account-access transaction.

Latest main was reconciled with the committed, already deployed Stage 1 notice
and warm job-alert health baseline from `6572a3e9`; exact pre-activation drift
passed. No unfinished root/local overlays were included. The canonical backend
Dockerfile pins the exact currently deployed `d60a993d…` runtime; installed
Python/Alpine package inventories and the service user/group remain identical.
Two preflight build/runtime corrections stopped safely before traffic changes;
all evidence is retained. Validation: 612 backend tests passed (8 existing skips),
693 frontend tests, lint, production build/assets, migration checks without
applying migrations, fresh encrypted backup/readback/isolated restore, complete
runtime/source comparison, read-only form validation for all seven addresses,
public health and final independent drift. Their profile, credential, token and
access fingerprints are unchanged; zero invitation POSTs or emails occurred.

The existing notice API remains running as immediate route rollback. Every
original service, frontend asset, all 54 jobs, both workers, monitoring settings,
Gemini-disabled controls, held notifications, database and Sydney recovery data
are preserved. Evidence and original configuration:
`/var/lib/enter-manual-onboarding-20261220-r3/`; public receipts and prior baseline
are in `history/enter-manual-onboarding-20261220-r3/`. Future deployments must
start from this source/baseline rather than restoring an older active route.

## Admin job publishing — 20 December 2026

Deployed `enter-job-publishing-20261220-r1` from reviewed source
`fa8a38cf52b53c146ce3172cf87b7980121184a3`. Active API is
`enter-mumbai-test-backend-job-publishing-1`, image
`sha256:a40164e66a1dc1139f33dd2b09b1684533b23ece5e8daeea22d320359c3defbb`;
active frontend is `enter-mumbai-test-frontend-job-publishing-1`, image
`sha256:20f76e02d2f1715523117fd71c961451976e9238adca3a113e4768b4b56d5fd2`.

Admins and Superadmins can use Jobs → Add job → Save draft → Save & preview →
Publish. Structured fields follow the supplied job-description format. Published
additions use the existing Opportunities cards, filters, detail popup and application
flow. Draft edits leave the published snapshot unchanged; private preview disables
applications. Close removes a job from browsing while retaining its ID, audit history
and applications. Members' Candidates-only access remains unchanged. No publisher
mail, worker scan/replay, source-job republishing or deletion action was introduced.

Migration 0082 created only the two posting/audit tables (plus ordinary Django
migration/permission metadata); no existing business table or record was changed.
All 54 original source records/IDs and frontend publication/restoration contracts
remain byte-identical. Pre/post activation fingerprints verified every one of the
63 existing Career applications and 3,812 Opportunity applications, and all 3,017
candidate ownership links. Zero jobs were created or published by deployment, and
zero emails were sent. Candidate/account data, worker images/settings, the 28 held
notifications, backups and Sydney recovery data were preserved.

Final standard production verification passed 624 backend tests (8 existing skips),
699 frontend tests, lint, build and all 387 asset references. Exact drift and fresh
encrypted backup/readback/isolated restore passed before activation. Canonical
source, full API/frontend runtime configuration, unchanged installed packages,
nginx/security config and assets were checked before one warm gateway handover.
Previous frontend assets remain available for already open sessions. Private GET-only
editor/permission acceptance, public HTTPS/index/catalog, application preservation,
all original container identities and final independent drift passed after activation.
The live Add job form and 54-job Opportunities page were verified in the browser
without submitting any job or invitation.

All original services and rollback images/configuration are retained. Do not reverse
data-bearing 0082 on rollback. Complete evidence, private application fingerprints
and rollback files: `/var/lib/enter-job-publishing-20261220-r1/`; public receipts and
previous baseline: `history/enter-job-publishing-20261220-r1/`. See
`job-publishing-20261220/REVIEW.md` for workflow and local preview details. Future
work must use this source/baseline rather than replaying an older release helper.


## Duplicate job warning — 20 December 2026

Release `enter-job-duplicates-20261220-r1` is live on Mumbai from canonical source
`1cf1478a0ae90bc1559b56e7c029ecadbd5e5515`. Publishing compares normalized job title,
location and work mode with the original catalog and admin postings, including draft,
live and closed snapshots, excluding the posting being edited. A match pauses
publication without saving changes, retains the form, and displays matching jobs.
An administrator may explicitly choose **Publish as a separate opening** after review.
Changed content or matches and expired confirmations require a new review.

Production verification passed 640 backend tests (8 existing skips), 699 frontend
tests, lint, build and all 387 asset references. Tests include concurrent publication,
confirmation expiry and permissions. Fresh backup/readback/isolated restore, exact
pre/post drift and read-only live warning rendering passed. Browser verification
confirmed the updated live editor. No production job POST was submitted for testing.

All 54 original source jobs, 63 Career applications, 3,812 Opportunity applications
and 3,017 candidate ownership links were verified unchanged. There were no existing
admin-managed posting rows at activation. No migrations, sample jobs or emails were
created. Frontend, workers, all original services, rollback images and Sydney recovery
data remain unchanged. Evidence: `/var/lib/enter-job-duplicates-20261220-r1/`;
public receipts: `history/enter-job-duplicates-20261220-r1/`.


## Prepared candidate sheet importer — 21 December 2026 (not deployed)

The `codex/admin-candidate-import` branch adds a Candidates → Import candidates workflow for
Superadmins and Members with Candidates section access for a Google Sheets tab link, column matching, original
answer preview, duplicate-email skipping and resumable import of accessible, scanned
Drive PDF/DOCX resumes. Existing profiles/accounts and applications are never
overwritten, and no email or external resume processing is triggered. Migration
0083 creates receipt tables only. Production activation and real Google integration
are pending; the live baseline is intentionally unchanged. See
`candidate-import-20261221/README.md` for private connection setup, limitations,
local preview and rollout requirements.


Prepared bulk-resume follow-up on the same branch adds direct multiple PDF/DOCX
uploads inside Candidates → Import candidates, with private scanning, local detail
preview/correction, duplicate checks and the same Member Candidates-access rule.
Direct uploads need no Google connection. Additive 0084 changes import receipt
metadata only. Production activation remains pending, and must include the updated
cleanup-worker source to preserve staging files and expire them safely. Existing
jobs/applications and the live baseline remain unchanged. See the importer README
for limits, retention, test evidence and deployment requirements.

## Candidate bulk importer and private Google connection — 21 December 2026

Deployed `enter-candidate-import-20261221-r1` from canonical application source
`ac30283196a8fcb55688b9c1be8d873a696c7ea6`, with the reviewed mount-check controller
correction `3018a34d`. The live API is `enter-mumbai-test-backend-candidate-import-1`;
the resume worker received only the import models, staging-file protection and
imported-profile retention changes on its retained runtime. Existing extraction,
worker configuration, job-alert worker, frontend and rollback services are preserved.

Candidates → Import candidates supports PDF/DOCX batches or a Google Sheets tab,
private review, duplicate-email skipping and explicit confirmed import. Members with
Candidates access can use their own batches without a new permission checkbox.
The separate private Google service-account credential is mounted read-only; both
read-only API scopes and the supplied Hiring Drive sheet were verified from Mumbai.
At setup, 12 linked resumes were already readable; 810 require owner access. No
sharing requests/notifications or real import POSTs were submitted during activation.

Migrations 0083–0084 add import receipt tables/fields only. All 3,017 pre-existing
profiles, 63 Career applications, 3,816 Opportunity applications, resumes, accounts
and 54 original source jobs passed preservation checks. No emails were sent. Do not
reverse these receipt migrations after real imports. Private credentials, uploaded
files, business fingerprints and other private receipts must stay out of Git.

Validation: 696 backend tests passed (8 existing skips), 699 frontend tests, lint,
production build and 387 asset references. Fresh encrypted backup/readback/isolated
restore, pre/post live drift, strict runtime/mount comparison, Google read access,
GET-only importer acceptance and the live browser UI passed. The first mount-check
attempt stopped before schema/traffic changes and verified the old baseline; its
evidence is retained. Complete release/rollback evidence:
`/var/lib/enter-candidate-import-20261221-r1/`; public receipts:
`history/enter-candidate-import-20261221-r1/`.

## Imported Education field boundary — 21 December 2026

Deployed `enter-import-education-20261221-r1` from canonical application source
`f848286e4955640342ec181a80a4b9d9d5a199ad`. Active API is
`enter-mumbai-test-backend-import-education-1`, image
`sha256:d07072941e6424384252d5ae9476e1eec2ac5a588ba9797a45793005d040dd3a`.
The importer stops Education at clearly labelled salary/CTC/compensation or
notice-period/availability details while preserving those separate fields.
Academic prose and institution names containing related words remain supported.
Existing profiles, applications, resumes and old import previews are not rewritten;
the fix applies when preparing a new upload/import preview.

Validation: 721 backend tests passed (8 existing skips), 699 frontend tests, Ruff,
lint, canonical build and 387 asset references. Fresh verified backup, exact drift,
runtime parity, source hashes, read-only synthetic subprocess checks and final
independent drift passed. A fresh live PDF upload through the real scanner/private
preview path showed only degree/institute/dates in Education and separate salary
and notice values. The test remained unconfirmed/unimported; it created no profile
or application and sent no emails. All 3,017 pre-existing profiles, 63 Career
applications, 3,816 Opportunity applications and the existing preview passed
post-test preservation comparison. Frontend, both workers, Google credential mount,
54 original jobs, old APIs and other runtime settings remain unchanged. No migrations
or historical reprocessing ran.

The first acceptance attempt stopped before traffic activation because its fixture
needed a PDF-generation package absent from production. The corrected controller
(`a8b97eff`) builds a minimal synthetic DOCX with the standard library, without
adding runtime dependencies. Canonical application source/image are unchanged by
that controller correction. Complete evidence and rollback state:
`/var/lib/enter-import-education-20261221-r1/`; public receipts:
`history/enter-import-education-20261221-r1/`.

## Confirmed candidate blanks and readable admin text — 21 December 2026

Deployed `enter-candidate-cleanup-20261221-r1` from canonical source revision
`8efb6d9f72f3b39769a20179590efe0976d7a49a`. Active API is
`enter-mumbai-test-backend-candidate-cleanup-1`, image
`sha256:f1d7fca94ba30810d4efe6458983210568ec3c17918d1ced0b77b2310fb6ce73`.
Candidate spreadsheet cells and headers wrap instead of silently using ellipsis;
long values use compact three-line previews and read-only Show more / Show less.
Live browser checks confirmed wrapping, complete expanded text and keyboard collapse.
No table edit, application, import or email request is made by expansion.

A separate authorized guarded transaction filled 31 confirmed blank fields across
29 profiles from exact stored resume evidence. All nonblank answers, known edited
fields, unresolved conflicts and uncertain findings were left unchanged. Fresh full
profile/latest-resume digests, edit history, row locks and current admin supplements
were rechecked before updates. Full before/after fingerprints and expected-row
comparisons confirmed only those fields changed, retaining timestamps, ownership,
all 3,012 profiles, 3,135 resumes, 4,560 work-history rows, 63 Career applications,
3,816 Opportunity applications, accounts, memberships and import records. No mails,
notifications, historical reprocessing, migrations or new applications were created.
The original 54 source jobs, frontend, both workers, private Google mount and previous
API services remain intact. Private plans, recovery receipts and candidate records
stay outside Git in restricted local backups and server evidence.

Validation: 735 backend tests passed (8 existing skips), 702 frontend tests passed,
lint/Ruff, canonical build and all 387 asset references passed. Exact drift, fresh
backup/readback/isolated restore, unchanged runtime packages, read-only acceptance,
protected-data checks, warm handover and independent post-release drift passed.
The first attempt stopped before build or traffic changes because a preservation
probe used the old TeamMembership name. The corrected probe uses StaffMembership;
the early-stop baseline was independently verified before the guarded retry. The
initial source commit is `66d22ea0`; controller-only correction is `8efb6d9f`.
Complete evidence: `/var/lib/enter-candidate-cleanup-20261221-r1/`; aggregate public
receipts: `history/enter-candidate-cleanup-20261221-r1/`.

## Compact Skills and highest-college display — 21 December 2026

Deployed `enter-compact-columns-20261221-r1` from canonical source revision
`ba17c6a324f13792ef8fc533781f9f70d894696a`. Active API is
`enter-mumbai-test-backend-compact-columns-1`, image
`sha256:0975f1995627a709fb33a11cbb7773eebe71ea60e3a627f8420994ab04982457`.
Candidates and Career Applications show up to six supported, normalized,
role-relevant skills and only the college/university name from the highest
identifiable qualification. Unknown institutions remain blank. View all skills
and View education controls are absent; browsing rows stay 70 pixels high.
Original Skills/Education stay saved, fully searchable/matchable, copyable and
available on detail pages. No original answer is deleted, overwritten or backfilled.

Warm-up acceptance rendered all 3,012 candidates and 63 career applications in a
read-only transaction before handover. Private whole-row fingerprints verified
preservation of all pre-existing profiles, resumes, work history, accounts,
memberships, imports, notifications, 63 Career applications and 3,816 Opportunity
applications. Search fields and filter/matching/API source are unchanged. Live
browser checks confirmed 500 displayed Candidate rows and all 63 Career rows at
70 pixels, a maximum of six summary skills, no removed controls, and successful
search for an original skill omitted from the six-skill summary. No record edits
were submitted. No paid AI, resume reprocessing, migrations, imports or emails ran.

Validation: 753 backend tests passed (8 existing skips), 702 frontend tests passed,
Ruff/ESLint, canonical build and 387 asset references passed. Exact drift, fresh
backup/readback/isolated restore, source/runtime/mount parity, protected-data checks,
warm gateway handover and independent final drift passed. The original 54 source
jobs, frontend, both workers, read-only Google connection and all old API services
remain intact. Complete private release/rollback evidence:
`/var/lib/enter-compact-columns-20261221-r1/`; allowlisted aggregate receipts:
`history/enter-compact-columns-20261221-r1/`. See
`compact-admin-columns-20261221.md` for projection behavior and data boundaries.

### Education selection and clipboard consistency — 21 December 2026

Mumbai now uses source `a6f2c28cbd8345b7c0d3b67d6bab17a36844c85b`.
Education cells, selected-value bars and copied Education values show only the
highest identified qualification institution. Full source data remains unchanged.
See [release evidence](education-display-20261221/README.md) and the current live baseline.

## Imported candidate dates — 21 December 2026

Deployed `enter-imported-dates-20261221-r1` from canonical source
`3d7ca0853c465045638292360445238df7b04a4a`. The Candidates list labels
the existing import receipt time as **Imported** for profiles without a real
submission date; genuine submission dates remain unchanged. No candidate data,
permissions, frontend, workers or infrastructure changed. Local suites, fresh
backup/readback/restore, exact drift, protected-record comparison, live Admin
acceptance and service health all passed. See
[release evidence](imported-dates-20261221/README.md).

## Candidate Admin evidence summaries — 21 December 2026

Deployed `enter-candidate-accuracy-20261221-r1` from canonical source commit
`1d2aeb5075afef619e26179b2e10ec08d9a19425`. Education now suppresses
ongoing-only qualifications, and the Candidates list ranks up to five saved
skills using current designation and clean CV evidence. The complete skills
remain available for search and matching. Read-only live acceptance checked all
2,628 submitted profiles. Backup/readback/isolated restore, source checks, local
tests, drift, original-service preservation and post-switch health passed. No
candidate data was edited by the display release. See
[accuracy evidence](candidate-accuracy-20261221/README.md).

## Admin filters with 50-row pagination — 21 December 2026

Deployed `enter-admin-filters-20261221-r2` from canonical source revision
`273f455fdd50c077c28107217def5393766a51fa`. Career Applications has a
searchable database-backed Role / Designation dropdown. Candidate filters,
combined filtering, search, sorting and Clear all work over the full permitted
database while retaining 50 rows per page. Live browser and read-only database
checks passed; the verified backup, protected-record checks, post-switch drift
and production health passed. Server render was 0.854 seconds before and 1.055
seconds after (50 rows and 5 SQL queries both times). Existing data, frontend
and workers remained intact. See [release evidence](admin-filters-20261221/README.md).

## Consolidated Privacy Policy v1.9 and Google registration — 22 December 2026

Deployed `enter-google-signup-v19-20261222-r2` from protected GitHub `main`
`cdde70adede60ed1f4c53d5d94ee88adb7836f2e`. The exact v1.9 Privacy
Policy and Terms v1.7 hashes are pinned to Dikshita's consolidated management
approval and subsequent amendment. New Google candidate registration is ready
under the approved no-notice mechanism; the existing frontend and candidate
journey are unchanged. No Terms acceptance or age declaration is inferred from
Google identity verification. Historical consent records were not modified.

The first staged attempt stopped before traffic switched because its loopback
Google-configuration probe omitted the production Host header. PR #4 corrected
the probe and retained its assertions. The guarded r2 activation passed the
staged and public signup gates, exact source and runtime checks, migration check,
read-only Admin acceptance, fresh encrypted backup with checksum readback and
isolated restore, protected-record comparison and independent post-switch drift.
At activation, 3,015 candidate profiles, 3,825 opportunity applications,
63 career applications and 822 imported rows were preserved. No migration,
candidate data update, email, frontend image or worker replacement occurred.

The existing monitor timer remains active and now checks the public read-only
signup readiness endpoint. Its source was updated atomically with prior bytes
retained. Rollback evidence, original Compose and gateway bytes, original monitor
source and protected-data snapshots are under
`/var/lib/enter-google-signup-v19-20261222-r2/`. Roll back routing, Compose and
monitor source from those exact retained files; leave candidate data and consent
history intact. The original backend remains healthy as standby. Sheba reported
successful live tests of new Google registration, existing Google login and
email login. A read-only check of the resulting Google registration audit record
at 06:20 UTC confirmed the v1.9 Privacy Policy hash, approval hash and actual
account creation; no Terms acceptance or age declaration was inferred. The
routine monitor creates no candidate accounts.

## Shareable hiring and testimonials links — 22 December 2026

Deployed `enter-share-links-20261222-r1` from canonical main
`67e4ebb078de35cec0ba0ec3fe09fdb0d9b950fe`. `/#hire-talent` opens the
existing hiring enquiry popup; closing restores `#enter-home` without reloading.
`/#testimonials` scrolls to the existing heading without opening a popup.
Direct entry, refresh and history navigation work on desktop and mobile.

Only the frontend image reference changed. The Google signup fix, Privacy Policy
v1.9, backend, workers, monitoring and existing records remain preserved.
Exclusive lock, exact pre/post drift, staged runtime parity, signup readiness,
fresh encrypted backup/readback/isolated restore and protected-record comparison
passed. Validation: 706 frontend tests, 773 backend tests (8 existing skips),
67 release-safeguard tests, full lint, canonical build and 387 asset references.
See [release record](share-links-20261222/README.md).
