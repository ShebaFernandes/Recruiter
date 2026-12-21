# ENTER Admin filter release — 21 December 2026

## Scope

Career Applications offers a searchable Role / Designation dropdown from actual
application positions and designations. Formatting duplicates are combined;
different titles remain distinct. Selected roles match exact saved aliases.

Candidate filtering uses the complete saved skills list and saved/evidence-bound
education values, independent of the shortened display. The latest-job filter
checks the latest application shown in the list; imported-date filtering uses the
recorded import timestamp. Search, sorting, counts and pagination operate on
the full permitted database. Clear all resets filters, search and sort. The
existing **50 rows per page**, editing, permissions and candidate data remain.

## Validation and release path

- Full backend suite: 767 passed, 8 skipped.
- Focused Career/Candidate filter regression after Clear all change: 20 passed.
- Frontend suite: 704 passed; lint, build and asset check passed.
- Synthetic 2,628-row college filter scan: 0.175 seconds, 20 SQL queries.
- Reviewed source contract: 54 job IDs, 1,042 canonical source files.
- PR #2's required GitHub check passed before the pagination revision.

The separately tested 500-row release was rolled back after live server render
time rose from 0.854 seconds at 50 rows to 6.325–8.393 seconds at 500 rows.
Independent drift confirmed restoration of the previous Admin and all running
services. The 500-row performance work is separate. The revised 50-row source
requires focused tests, reviewed source check and GitHub check before activation.

Read-only live server render before activation: 3,015 candidate results, 50
rows, 0.854 seconds, 5 SQL queries and 291,580 HTML bytes. This measures
server rendering inside the active production container, excluding network and
browser rendering. The same timing script will be run after activation.

## Release gates

The release controller in `release/deploy_admin_filters.py` is prepared for a
verified recent backup with readback and isolated restore, exact live drift,
runtime/source parity, a warm service, read-only Admin acceptance, protection of
the original services and business records, a guarded traffic switch and
automatic rollback on failed checks. No migration or email action is required.

This branch descends from the exact deployed source. Protected `main` merges
remain subject to repository checks and are separate from this validated
release-branch activation. No data migration, candidate update, email,
frontend change or AWS resource increase is part of this release.
