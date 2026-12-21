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
passed 40 focused tests, Ruff, the reviewed source check and GitHub's required
canonical-source check before activation.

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

## Production result

Deployed `enter-admin-filters-20261221-r2` in Mumbai from source revision
`273f455fdd50c077c28107217def5393766a51fa` after a fresh verified backup,
readback and isolated restore. The guarded activation, post-switch drift and
public health checks passed. The original frontend and workers stayed running;
no migrations, candidate edits, job posts or emails occurred. All 3,015
candidate profiles, 63 Career Applications, 3,824 Opportunity Applications,
822 import rows and 54 source jobs were preserved. Private release and rollback
evidence is under `/var/lib/enter-admin-filters-20261221-r2/`.

Live browser checks confirmed the database-backed searchable role dropdown,
correct selected-role result, the Submitted filter (2,629 results), a distinct
second 50-row page, combined Submitted + Opportunities not listed filtering
(148 results), and Clear all restoring 3,015 results. A read-only production
filter matrix also passed status, application type, notice, location, full
skills, education, role, experience bounds, current and expected CTC, search,
sorting and a three-filter combination. Results and pagination were evaluated
over the full database. Production acceptance confirmed the underlying skill
filter found a saved skill beyond page one and 6 normalized Career role options.

The same read-only server-render measurement was 0.854 seconds before and
1.055 seconds after activation, with 5 SQL queries and 50 rows in both cases.
The 0.201-second increase is a single-run observation, not a load-test result.
The public readiness endpoint and Admin login both returned HTTP 200 in about
0.09 seconds after activation. All production containers were running, with
the active backend and other health-checked services healthy.
