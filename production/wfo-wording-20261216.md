# WFO wording and Lead HR experience — 16 December 2026

Published from verified main `01e3fcb` and source revision `718d70496f51229d17188ff8e05d8c8aa185f2c5`. The 52 stable job IDs and all other fields are preserved, except case-insensitive “Work from office” wording becomes “WFO” and Lead HR experience changes from 12–15 Years to 12+ Years. Combined modes retain their meaning as “WFO / Remote”. No duplicate description-body summary line was introduced; the existing structured overview remains.

The frontend and backend matching aliases normalize WFO to the same existing on-site preference. No resume extraction code, candidate records, workers, migrations, Gemini/AI switches, gateway, monitoring configuration, resources or notification ledgers were changed. The separate matching-email worker retains its exact image/source/limits. No notification scan, replay, ID regeneration or historical notification release was run. Existing per-candidate/job delivery deduplication remains intact.

Validation: focused restoration, listing/filter and matching tests; 55 backend discovery/email checks; explicit WFO/on-site alias regression; lint, production build, asset checks and source guard. Native readiness and bounded frontend HTTP/content verification passed. Local preview at 127.0.0.1:5174 and 127.0.0.1:8010 uses its isolated database; root frontend/backend and unfinished local overlays were preserved. Local catalog files were reconciled to the current 52-job catalog, and local WFO filtering/Lead HR details visually verified.

Final independent source/image/public-asset/catalog/worker/configuration comparison passed at 2026-12-16T08:55:15.139746+00:00. Private release/rollback evidence: `/var/lib/enter-wfo-wording-20261216-r1/`.
