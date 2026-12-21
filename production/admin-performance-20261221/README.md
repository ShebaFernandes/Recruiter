# Admin initial-load performance — local review

Opening `/admin/` redirects to the Candidates spreadsheet. The previous page
rendered 500 candidates and fetched each candidate's deferred `location` field
separately. This change includes location in the existing list query and renders
50 rows per page in Candidates and Career applications. Spreadsheet row numbers
and cell references use the server's page number and size. Search and filtering
still run against the complete permission-scoped queryset before pagination.

Base: GitHub main `868bc731ff1fc33ad5e0c30155ba5469e131c18e`.
Live baseline: `enter-education-display-20261221-r1`, application source
`a6f2c28cbd8345b7c0d3b67d6bab17a36844c85b` in Mumbai.

## Measured local comparison

Three requests per version, 501 fictional candidates in a disposable PostgreSQL
database; median server-side request/render duration. The previous configuration
was reproduced in-process with 500 rows and deferred location; the same code,
database, fixtures and host were used for both variants. These timings exclude
browser/network time and are not a claim about post-deployment live latency.

| Measure | Previous | Optimized |
| --- | ---: | ---: |
| Initial rows | 500 | 50 |
| Database requests | 509 | 9 |
| Median server render | 0.9473 seconds | 0.0530 seconds |
| HTML size | 1,115,636 bytes | 132,905 bytes |

This is approximately 94% less server render time and 88% less HTML.
Aggregate samples are in `benchmark.json`.

The authenticated live Candidates page had one successful browser reload sample
of 8.253 seconds before this change. Browser automation time is included; other
attempts encountered automation timeouts and are not usable timing samples.
Repeat the same browser reload-to-visible-spreadsheet check after approved
activation, and also check the `/admin/` entry path. Do not claim live improvement
before that measurement.

## Preservation and review

No candidate/application data changes, migrations, dependency updates, runtime
changes or infrastructure upgrades. Existing Skills and highest-college Education
projections, saved original values, editing, permissions, filters, sorting, resume
links and admin navigation remain. All records remain accessible through pages
and database-wide search/filters. The optional show-all parameter cannot bypass
the 50-row page bound.

Local browser verification confirmed 50 rows, rows 51–100 on page two and a search
finding a record beyond the initial page. Regression coverage also locates a
candidate on page three using name/skills/location search and individual/combined
filters (skills, location, college, notice, experience, salary, role, company and
status), with a complete before/after candidate-data equality assertion.
The existing 501-record permission/filter pagination test now verifies page two
and the final eleventh page.

Preview: http://127.0.0.1:8010/admin/ using the existing isolated
`enter_candidate_import_preview` local database and safe settings from
`scripts/run_current_preview.py`. Only synthetic preview rows were added; existing
local rows and root development trees were preserved.

## Deployment boundary

Prepared locally only. Explicit user approval is required before activation.
The read-only `preflight.py` checks Mumbai health, memory/disk gates, availability
of the existing deployment lock, retained rollback images, and the most recent
successful backup/readback/isolated-restore receipt (under two hours old).
It cannot deploy, restart services, change the baseline or write production data.
Run the standard exact production drift gate as well.

After approval, acquire the exclusive deployment lock, repeat drift and fresh
backup/readback/isolated-restore gates immediately before activation, and use a
reviewed backend-only replacement preserving live Compose configuration, gateway
policy, frontend, workers, rollback services and all stored records. Compare
private preservation fingerprints around activation. Do not touch retained Sydney
data, run migrations, send mail or invoke paid AI. Verify the authenticated live
page, global search/filters, editing permissions and actual browser loading speed,
then commit the new baseline and source revision with allowlisted aggregate
receipts. The preparation preflight is not a substitute for activation-time gates.

## Final local validation

`make production-verify` passed: 758 backend tests, 8 existing skips; 704 frontend
tests; frontend lint; production build; all 387 built asset references present.
The new performance regression test passes Ruff. Source-manifest and diff checks
passed. Browser verification used only the required local admin address and
fictional records. The source manifest changes exactly seven application/test
files; no job catalogs, models, migrations, dependency locks or runtime settings
changed. Full logs and the local preview screenshot remain in ignored
`backups/admin-performance-preview/`.

## Verified Mumbai release

Deployed source `c97194c50d9907243a85bf9f49622d6f8a9bfdbd` on 21 December
2026 using the guarded backend replacement. The fresh backup/readback/isolated
restore, exact pre/post drift, image/source, no-migration and record preservation
gates passed. All production services are healthy. The frontend, workers,
existing running services and rollback API remain available with their previous
images and resource limits.

Live admin browser verification: the first authenticated `/admin/` navigation
completed in 7.243 seconds, then three Candidates reloads took 1.378, 1.506 and
0.799 seconds (median 1.378 seconds). The previous successful reload sample
was 8.253 seconds. Browser automation overhead and differing cache conditions
limit that single-sample before/after comparison; the controlled local benchmark
above showed the server work reduction. The Candidates page shows 50 rows,
page two starts at row 51, search finds a candidate from page two, and the
Engineering filter and editing controls work. The live edit path was exercised;
private record fingerprints show zero candidate, application or resume changes
during verification.

The final post-release drift gate passed across image IDs, public/backend files,
catalog, gateway, Compose configuration, worker sources and limits, monitoring,
standby API and backup verifier. Aggregate release results are in `result.json`
and `live-verification.json`; private data fingerprints remain off Git.
