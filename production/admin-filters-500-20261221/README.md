# ENTER Admin filters and 500-row pagination — 21 December 2026

## Scope

The candidate list now shows up to 500 matching rows per page. Filtering,
search, sorting, totals and pagination operate on the complete permitted
queryset before the page is selected. Clear all resets the entire list view.
Career Applications offers a searchable list of roles and designations drawn
from the application database, with formatting duplicates combined and distinct
titles kept separate. A selected role matches the exact underlying position or
designation aliases.

Candidate filtering uses the complete saved skills list and saved/evidence-bound
education values, independent of the shortened display. The latest-job filter
checks the latest application shown in the list; imported-date filtering uses the
recorded import timestamp. Existing candidate records, edited values,
permissions and previous Admin column behavior are unchanged.

## Local evidence

- Full backend suite: 767 passed, 8 skipped.
- Focused Career/Candidate filter regression after Clear all change: 20 passed.
- Frontend suite: 704 passed; lint, build and asset check passed.
- Synthetic 500-row page: 0.558 seconds, 8 SQL queries, about 1.12 MB HTML.
- Synthetic 2,628-row college filter scan: 0.175 seconds, 20 SQL queries,
  compared with 36 queries before the narrowed evidence fetch.
- Reviewed source contract: 54 job IDs, 1,042 canonical source files.
- Read-only production drift at 13:44 UTC: all checks passed. No production
  writes or deployment occurred during this check.

The 50-row production page is the before-release pagination limit. A live
before/after loading-time comparison and live filter verification must be
recorded after activation. The local timings above are synthetic measurements,
not claims about production network or browser loading time.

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

GitHub `main` still needs reconciliation with the previously deployed source.
The protected-branch merge of the earlier deployed release was rejected by
automatic approval review. Do not activate this release until that merge is
explicitly authorized, completed and the resulting GitHub source is verified.
